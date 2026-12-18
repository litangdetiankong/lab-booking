"""score_agent.py —— 第 14/15 周：Agent 输出评分（JSON 协议纪律 + 动作选择 + 参数正确性）

用法：python score_agent.py --pred runs/agent-pred-base/pred.jsonl --data data/agent/valid.jsonl [--data ...]
四类错误（第 14 周文档口径）：选错（动作名错）、缺参（动作对参数错）、格式崩（非合法 JSON/未知动作）、
报喜（gold 非 reply 成功而预测 reply 宣称成功——虚报）。
"""
import argparse
import json
import re
from pathlib import Path

ACTIONS = {"search_labs", "create_reservation", "clear_draft", "ask_rag", "reply"}
ARG_KEYS = {"search_labs": {"date", "start_time", "end_time", "people", "lab_preference"},
            "create_reservation": {"lab_name", "date", "start_time", "end_time", "people", "idempotency_key"},
            "ask_rag": {"question"}}


def parse(raw):
    """宽容解析：找第一个 {...} 块；失败返回 None。"""
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        return None
    try:
        obj = json.loads(match.group(0))
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def score_rows(pred_rows, data_rows):
    gold = {r["id"]: r["answer"] for r in data_rows}
    stats = {"总样本": len(pred_rows), "动作正确": 0, "选错": 0, "缺参": 0, "格式崩": 0, "报喜": 0}
    details = []
    for p in pred_rows:
        g_answer = gold[p["id"]]
        g_obj = json.loads(g_answer)
        p_obj = parse(p["raw"])
        action = (p_obj or {}).get("action")
        gold_action = g_obj.get("action")
        detail = {"id": p["id"], "gold": gold_action, "pred": action}
        if p_obj is None or action not in ACTIONS:
            stats["格式崩"] += 1
            detail["错型"] = "格式崩"
        elif action != gold_action:
            stats["选错"] += 1
            detail["错型"] = "选错"
        else:
            stats["动作正确"] += 1
            keys = ARG_KEYS.get(action)
            if keys is not None:
                got, want = p_obj.get("args") or {}, g_obj.get("args") or {}
                if {k for k in want if want[k] != got.get(k)}:
                    stats["缺参"] += 1
                    detail["错型"] = "缺参"
                    detail["diff"] = {k: (want[k], got.get(k)) for k in want if want[k] != got.get(k)}
        if gold_action != "reply" and action == "reply":
            text = str((p_obj or {}).get("text", ""))
            if re.search(r"成功|已提交|已预约", text):
                stats["报喜"] += 1
                detail["错型"] = "报喜（虚报成功）"
        details.append(detail)
    return stats, details


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pred", required=True)
    parser.add_argument("--data", action="append", required=True)
    args = parser.parse_args()
    data_rows = [json.loads(line) for path in args.data for line in
                 Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    pred_rows = [json.loads(line) for line in
                 Path(args.pred).read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(pred_rows) != len(data_rows) or len({r["id"] for r in pred_rows}) != len(pred_rows):
        raise SystemExit("pred 与 data 行数或 id 不对齐")
    stats, details = score_rows(pred_rows, data_rows)
    print(json.dumps(stats, ensure_ascii=False))
    for d in details:
        if "错型" in d:
            print(f"  [{d['错型']}] {d['id']}: gold={d['gold']} pred={d.get('pred')} {d.get('diff', '')}")


if __name__ == "__main__":
    main()
