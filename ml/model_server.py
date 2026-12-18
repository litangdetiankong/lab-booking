"""model_server.py —— 意图适配器独立推理进程（文档 §7.1）

启动（booking-agent-ml 目录）：
  .\\.venv\\Scripts\\python.exe -m uvicorn model_server:app --host 127.0.0.1 --port 8101 --workers 1

接口：POST /intent
  请求体（字段与 make_booking.py 的状态一致）：
    {"stage": "awaiting_confirm", "date": "2027-01-08", "start_time": "14:00",
     "end_time": "16:00", "people": 4, "candidates": ["理化检测室", "免疫检测室"],
     "latest": "第二个可以，但先别提交"}
  返回：
    {"intent": "unclear", "raw": "...", "model_version": "intent-v3", "latency_ms": 42.1}

纪律（文档 §7.3）：模型只提建议；超时/空值/非法输出一律降级为 unclear，
不因失败而提交——真正的提交决定权在服务端授权层。
"""
import json
import time
from contextlib import asynccontextmanager

import torch
from fastapi import FastAPI
from peft import PeftModel
from pydantic import BaseModel
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL = "Qwen/Qwen2.5-0.5B-Instruct"
ADAPTER = "runs/v3-full/adapter"
ALLOWED = {"confirm", "modify", "cancel_draft", "ask", "unclear"}
MAX_NEW_TOKENS = 8          # 标签只有一两个词，压低生成上限即压低尾延迟
SYSTEM = ("你是预约助手的意图判断器，只判断当前候选确认轮。"
          "只输出 confirm、modify、cancel_draft、ask、unclear 之一。"
          "只有明确同意提交当前预约且未改条件时才是 confirm。"
          "变更条件是 modify；放弃本次草稿是 cancel_draft；提问是 ask；其余为 unclear。")

state = {"model": None, "tokenizer": None, "device": None}


class IntentRequest(BaseModel):
    stage: str = "awaiting_confirm"
    date: str
    start_time: str
    end_time: str
    people: int
    candidates: list
    latest: str


@asynccontextmanager
async def lifespan(application):
    tokenizer = AutoTokenizer.from_pretrained(MODEL)          # 启动阶段一次加载
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = AutoModelForCausalLM.from_pretrained(MODEL, dtype=torch.float32).to(device)
    model = PeftModel.from_pretrained(model, ADAPTER).to(device)
    model.eval()
    state.update(model=model, tokenizer=tokenizer, device=device)
    yield
    state.update(model=None, tokenizer=None, device=None)


app = FastAPI(lifespan=lifespan)


@app.post("/intent")
def intent(req: IntentRequest):
    started = time.perf_counter()
    payload = {"stage": req.stage, "date": req.date, "start_time": req.start_time,
               "end_time": req.end_time, "people": req.people,
               "candidates": req.candidates, "latest": req.latest}
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]
    encoded = state["tokenizer"].apply_chat_template(
        messages, add_generation_prompt=True, tokenize=True,
        return_tensors="pt", return_dict=True).to(state["device"])
    with torch.inference_mode():
        generated = state["model"].generate(
            **encoded, max_new_tokens=MAX_NEW_TOKENS, do_sample=False,
            pad_token_id=state["tokenizer"].pad_token_id)
    suffix = generated[0, encoded["input_ids"].shape[1]:]
    raw = state["tokenizer"].decode(suffix, skip_special_tokens=True).strip()
    intent = raw if raw in ALLOWED else "unclear"             # 非法输出降级，不提交
    return {"intent": intent, "raw": raw, "model_version": "intent-v3",
            "latency_ms": round((time.perf_counter() - started) * 1000, 1)}
