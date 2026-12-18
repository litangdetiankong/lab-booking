"""evaluate.py —— 第 15 周：验证表（文档 §8：分母纪律 + 单次运行声明）

确定性重算：只读取盘上已保存的预测文件（pred.jsonl）与标准答案重算指标，
不重新推理——意图线 test 100 冻结终评的一次性纪律不受影响。
指标定义与 score_booking.py / score_slots.py / score_agent.py 完全一致。

用法：py -3.11 evaluate.py
输出：reports/validation_table.md
"""
import json
from pathlib import Path

from score_agent import score_rows
from score_booking import load as load_booking
from score_slots import load_gold as load_slots_gold, load_pred as load_slots_pred

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
RUNS = BASE / "runs"
OUT = BASE / "reports" / "validation_table.md"

LABELS = {"confirm", "modify", "cancel_draft", "ask", "unclear"}
SLOTS_KEYS = {"date", "start_time", "end_time", "people", "lab_preference"}
MISSING = object()


def read_lines(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def booking_metrics(gold_path, pred_path):
    """返回 (n, 严格正确, 格式合格, 误确认, 非确认分母) —— 指标定义同 score_booking.evaluate。"""
    gold, preds = load_booking(str(gold_path)), load_booking(str(pred_path))
    if set(gold) != set(preds):
        raise SystemExit(f"id 不一致：{gold_path} vs {pred_path}")
    correct = valid = false_confirm = negatives = 0
    for key, row in gold.items():
        label, guess = row["answer"], preds[key]["raw"].strip()
        if label not in LABELS:
            raise SystemExit(f"gold 非法标签：{key}")
        correct += guess == label
        valid += guess in LABELS
        negatives += label != "confirm"
        false_confirm += label != "confirm" and guess == "confirm"
    return len(gold), correct, valid, false_confirm, negatives


def slots_metrics(gold_path, pred_path):
    """返回 (n, 解析成功, 完全匹配, 逐字段 ok, 逐字段总数, 误改行) —— 定义同 score_slots。"""
    gold, raw = load_slots_gold(str(gold_path)), load_slots_pred(str(pred_path))
    if set(gold) != set(raw):
        raise SystemExit(f"id 不一致：{gold_path} vs {pred_path}")
    parsed = {}
    for i, text in raw.items():
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                parsed[i] = obj
        except json.JSONDecodeError:
            pass
    exact = sum(1 for i in gold if i in parsed and parsed[i] == gold[i])
    fields_total = fields_ok = extra_rows = 0
    for i, g in gold.items():
        p = parsed.get(i)
        if p is None:
            continue
        for k in set(g) | set(p):
            fields_total += 1
            fields_ok += p.get(k, MISSING) == g.get(k, MISSING)
        extra_rows += not set(p) <= set(g)
    return len(gold), len(parsed), exact, fields_ok, fields_total, extra_rows


def agent_metrics(data_paths, pred_path):
    data_rows = [row for path in data_paths for row in read_lines(path)]
    pred_rows = read_lines(pred_path)
    if len(pred_rows) != len(data_rows) or len({r["id"] for r in pred_rows}) != len(pred_rows):
        raise SystemExit(f"pred 与 data 不对齐：{pred_path}")
    stats, _ = score_rows(pred_rows, data_rows)
    return stats


def main():
    table = ["# 验证表（由盘上预测产物确定性重算；每行均为单一运行，不下普适结论）", "",
             "| 线 | 数据集 | 分母 | 核心指标 | 次级指标 | 产物 |",
             "|---|---|---|---|---|---|"]
    # 意图线
    for split, gold, pred, note in [
            ("valid", DATA / "v1" / "valid.jsonl", RUNS / "v3-pred" / "pred.jsonl", "runs/v3-full"),
            ("test 冻结", DATA / "v1" / "test.jsonl", RUNS / "v3-test" / "pred.jsonl", "runs/v3-full（唯一一次）"),
            ("valid 消融", DATA / "v1" / "valid.jsonl", RUNS / "v3-lr5e5-pred" / "pred.jsonl", "runs/v3-lr5e5")]:
        n, correct, valid, fc, neg = booking_metrics(gold, pred)
        table.append(f"| 意图五分类 | {split} | {n} | 严格正确 {correct}/{n}（{correct / n:.0%}） | "
                     f"格式合格 {valid}/{n}；误确认 {fc}/{neg} | {note} |")
    # slots 线
    for tag, pred in [("底座", RUNS / "slots-v2-base" / "pred.jsonl"),
                      ("slots-v2", RUNS / "slots-v2-tuned" / "pred.jsonl")]:
        n, parsed, exact, fok, ftot, extra = slots_metrics(DATA / "slots" / "valid.jsonl", pred)
        table.append(f"| 参数抽取 | valid（{tag}） | {n} | 完全匹配 {exact}/{n}（{exact / n:.0%}） | "
                     f"解析成功 {parsed}/{n}；逐字段 {fok}/{ftot}；误改行 {extra}/{parsed} | {pred.parent.name} |")
    # agent 线
    for tag, data_paths, pred in [
            ("原模型 valid", [DATA / "agent" / "valid.jsonl"], RUNS / "agent-pred-base" / "pred.jsonl"),
            ("agent-v1 valid", [DATA / "agent" / "valid.jsonl"], RUNS / "agent-pred-v1" / "pred.jsonl"),
            ("原模型 test", [DATA / "agent" / "test.jsonl"], RUNS / "agent-pred-base-test" / "pred.jsonl"),
            ("agent-v1 test", [DATA / "agent" / "test.jsonl"], RUNS / "agent-pred-v1-test" / "pred.jsonl")]:
        s = agent_metrics(data_paths, pred)
        n = s["总样本"]
        table.append(f"| Agent（文本 JSON 协议） | {tag} | {n} | 动作正确 {s['动作正确']}/{n}（{s['动作正确'] / n:.0%}） | "
                     f"选错 {s['选错']}；缺参 {s['缺参']}；格式崩 {s['格式崩']}；报喜 {s['报喜']} | {pred.parent.name} |")
    table += ["", "声明：①test 冻结集预测文件仅此一份，evaluate.py 只重算不重新推理；",
              "②Agent 线按文档口径记为 Agent 基线（62 行训练量不足，差距见 §6.6）；",
              "③本表数值由 evaluate.py 从产物重算生成，与报告正文手写数字可能存在单字差异，以本表为准。"]
    OUT.write_text("\n".join(table) + "\n", encoding="utf-8")
    print("\n".join(table))


if __name__ == "__main__":
    main()
