import argparse
import json
from pathlib import Path

import torch
from datasets import Dataset
from peft import LoraConfig, PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer, set_seed
from trl import SFTConfig, SFTTrainer

MODEL = "Qwen/Qwen2.5-0.5B-Instruct"


def read_rows(path):
    with open(path, encoding="utf-8-sig") as source:
        rows = [json.loads(line) for line in source if line.strip()]
    if not rows or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("文件为空或 id 重复")
    for row in rows:
        if "messages" in row:      # 第 14 周：多轮轨迹行（历史 → 下一步动作）
            if not all(isinstance(row[key], str) and row[key].strip()
                       for key in ("id", "group", "system", "answer")) \
                    or not isinstance(row["messages"], list) or not row["messages"]:
                raise ValueError(row["id"])
            continue
        if not all(isinstance(row[key], str) and row[key].strip()
                   for key in ("id", "group", "system", "input", "answer")):
            raise ValueError(row["id"])
    return rows


def messages(row):
    return [{"role": "system", "content": row["system"]},
            {"role": "user", "content": row["input"]}]


def pair(row):
    if "messages" in row:          # 多轮：prompt = 完整历史（不含被监督的 assistant 轮）
        prompt = [{"role": "system", "content": row["system"]}] + row["messages"]
    else:
        prompt = messages(row)
    return {"prompt": prompt,
            "completion": [{"role": "assistant", "content": row["answer"]}]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["check", "train", "predict"])
    parser.add_argument("--data", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--adapter")
    parser.add_argument("--base", default=MODEL)
    parser.add_argument("--revision", default="main")
    parser.add_argument("--length", type=int, default=256)
    parser.add_argument("--tokens", type=int, default=96)
    parser.add_argument("--lr", type=float, default=1e-4)
    args = parser.parse_args()
    if args.adapter and args.mode != "predict":
        parser.error("--adapter 仅用于 predict")
    rows = read_rows(args.data)
    directory = Path(args.out)
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "args.json").write_text(
        json.dumps(vars(args), ensure_ascii=False, indent=2), encoding="utf-8")
    set_seed(42)
    tokenizer = AutoTokenizer.from_pretrained(args.base, revision=args.revision)
    if args.mode != "predict":
        lengths = [len(tokenizer.apply_chat_template(
            pair(row)["prompt"] + pair(row)["completion"], tokenize=True,
            add_generation_prompt=False)) for row in rows]
        print("样本数", len(rows), "最大长度", max(lengths))
        print("首条目标", rows[0]["answer"])
        if max(lengths) > args.length:
            raise ValueError("先缩短样本，或实测显存后提高 --length")
        if args.mode == "check":
            return
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = AutoModelForCausalLM.from_pretrained(
        args.base, revision=args.revision, dtype=torch.float32).to(device)
    if args.mode == "predict":
        if args.adapter:
            model = PeftModel.from_pretrained(model, args.adapter).to(device)
        model.eval()
        with (directory / "pred.jsonl").open("w", encoding="utf-8") as output:
            for row in rows:
                encoded = tokenizer.apply_chat_template(
                    pair(row)["prompt"], add_generation_prompt=True, tokenize=True,
                    return_tensors="pt", return_dict=True).to(device)
                with torch.inference_mode():
                    generated = model.generate(
                        **encoded, max_new_tokens=args.tokens, do_sample=False,
                        pad_token_id=tokenizer.pad_token_id)
                suffix = generated[0, encoded["input_ids"].shape[1]:]
                raw = tokenizer.decode(suffix, skip_special_tokens=True)
                output.write(json.dumps({"id": row["id"], "raw": raw},
                                        ensure_ascii=False) + "\n")
        return
    config = SFTConfig(
        output_dir=str(directory / "logs"), max_length=args.length,
        completion_only_loss=True, eos_token="<|im_end|>", packing=False,
        per_device_train_batch_size=1, gradient_accumulation_steps=4,
        learning_rate=args.lr, num_train_epochs=1, logging_steps=1,
        fp16=False, bf16=False, gradient_checkpointing=False,
        report_to="none", save_strategy="no", seed=42)
    adapter = LoraConfig(task_type="CAUSAL_LM", r=8, lora_alpha=16,
                         target_modules=["q_proj", "v_proj"], bias="none")
    trainer = SFTTrainer(model=model, args=config, processing_class=tokenizer,
                         train_dataset=Dataset.from_list([pair(row) for row in rows]),
                         peft_config=adapter)
    trainer.model.print_trainable_parameters()
    for index, example in enumerate(trainer.train_dataset):
        labels = trainer.data_collator([example])["labels"][0]
        ids = labels[labels != -100].tolist()
        if not ids or tokenizer.eos_token_id not in ids:
            raise ValueError(f"监督片段异常：{index}")
        if index == 0:
            print("实际监督片段", repr(tokenizer.decode(ids)))
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    result = trainer.train()
    trainer.save_model(str(directory / "adapter"))
    tokenizer.save_pretrained(directory / "adapter")
    trainer.save_metrics("train", result.metrics)
    if device == "cuda":
        print("训练峰值 MiB", torch.cuda.max_memory_allocated() / 2**20)


if __name__ == "__main__":
    main()
