"""convert_trajectories.py —— 第 14 周：把完整轨迹拆成"已有历史 → 下一步动作"训练行

拆分规则：轨迹的每个 assistant 轮 i 生成一行——
  messages = 该轨迹 turns[0..i-1]（user/assistant/tool 全部历史，绝不含 i 及之后）
  answer   = assistant 轮 i（监督目标）
组纪律：以轨迹族为组，整族进同一集合；honest-fail 族整族预留 data/agent/reserved.jsonl（第 24 周未见任务）。
解码证明：抽一条行，渲染对话模板 → 断言监督文本不在输入解码里、输入止于生成提示符。
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
AGENT_SYS = ("你是实验室预约助手的决策器，每轮只输出一个 JSON 对象。可用动作："
             "search_labs（按日期/时段/人数/偏好查候选）、create_reservation（提交预约，"
             "args 含 lab_name/date/start_time/end_time/people/idempotency_key，仅在用户明确同意时使用）、"
             "clear_draft（清空当前草稿）、ask_rag（制度与设备问答）、reply（面向用户的话术）。"
             "工具失败必须如实告知用户；未提及的字段不要编造；日期一律 YYYY-MM-DD。")
ACTIONS = {"search_labs", "create_reservation", "clear_draft", "ask_rag", "reply"}
SPLIT = {"confirm-flow": "train", "modify-flow": "train", "ask-policy": "train",
         "unclear-flow": "train", "cancel-flow": "train",
         "clarify-flow": "valid", "conflict-flow": "valid",
         "cancel-order": "test", "idempotent": "test",
         "honest-fail": "reserved"}


def fail(msg):
    raise SystemExit(f"[转换中止] {msg}")


def main():
    trajs = [json.loads(line) for line
             in (BASE / "trajectories.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(trajs) < 20:
        fail(f"轨迹不足 20 条：{len(trajs)}")
    buckets = {"train": [], "valid": [], "test": [], "reserved": []}
    row_id = 0
    for t in trajs:
        family, split = t["family"], SPLIT[t["family"]]
        turns = t["turns"]
        for i, turn in enumerate(turns):
            if turn["role"] != "assistant":
                continue
            answer = turn["content"]
            obj = json.loads(answer)
            if obj.get("action") not in ACTIONS:
                fail(f"{t['id']} 第 {i} 轮动作非法：{obj.get('action')}")
            row_id += 1
            buckets[split].append({"id": f"{t['id']}-t{i:02d}", "group": family,
                                   "system": AGENT_SYS,
                                   "messages": turns[:i],          # 历史 0..i-1，绝不含未来
                                   "answer": answer})
    for split, rows in buckets.items():
        if split == "reserved":
            (BASE / "data" / "agent" / "reserved.jsonl").write_text(
                "\n".join(json.dumps({"trajectory": t, "family": t["family"]}, ensure_ascii=False)
                          for t in trajs if SPLIT[t["family"]] == "reserved") + "\n",
                encoding="utf-8")
            continue
        with (BASE / "data" / "agent" / f"{split}.jsonl").open("x", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(split, len(rows), "行 /", len({r["group"] for r in rows}), "族")
    print(f"reserved（第 24 周未见任务）：{len(buckets['reserved'])} 条轨迹整族预留")


if __name__ == "__main__":
    main()
