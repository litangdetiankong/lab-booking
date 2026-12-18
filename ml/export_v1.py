"""把 data/v1/ 标注表导出为五字段训练格式。

标注表（学员手工维护，是"源代码"；导出物是衍生品）：
  data/v1/annotations.jsonl  每行 8 字段：
      id / group / stage / draft / candidates / latest / answer / reason
  data/v1/group_split.json   {"组名": "train|valid|test"} 整组分派，同组不跨集合

用法：py -3.11 export_v1.py
输出：data/v1/train.jsonl / valid.jsonl / test.jsonl（"x" 模式，已存在即报错）

不变量（全部由本脚本强制，不靠自觉——第 2 周"三类之和=输入行数"的验证习惯）：
  1) id 全局唯一          2) answer ∈ 五类      3) reason 非空
  4) stage 恒为 awaiting_confirm                 5) 组不跨集合
  6) 同源输入不跨集合（压空白指纹查重）
  7) input 只含状态字段，永不含 answer/reason（文档 §3.3 第 3 条）
draft 允许在必填四键之外带额外字段（如 lab_preference），会原样进入 input。
"""
import json
from collections import Counter
from pathlib import Path

# 系统提示与 make_booking.py 逐字一致：所有集合共用（文档 §3.3 第 3 条）
SYSTEM = ("你是预约助手的意图判断器，只判断当前候选确认轮。"
          "只输出 confirm、modify、cancel_draft、ask、unclear 之一。"
          "只有明确同意提交当前预约且未改条件时才是 confirm。"
          "变更条件是 modify；放弃本次草稿是 cancel_draft；提问是 ask；其余为 unclear。")

LABELS = {"confirm", "modify", "cancel_draft", "ask", "unclear"}
DRAFT_KEYS = {"date", "start_time", "end_time", "people"}   # 必填四键
SPLITS = ("train", "valid", "test")
FIELDS = ("id", "group", "stage", "draft", "candidates", "latest", "answer", "reason")
V1 = Path(__file__).resolve().parent / "data" / "v1"


def fail(message):
    raise SystemExit(f"[导出中止] {message}")


def load_annotations():
    rows = []
    for name in ("annotations.jsonl", "annotations_gen.jsonl"):
        path = V1 / name
        if not path.exists():
            if name == "annotations.jsonl":
                fail(f"{name} 不存在")
            continue          # annotations_gen.jsonl 是可选的：扩量前只有手标表
        for lineno, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                rows.append((name, lineno, json.loads(line)))
            except json.JSONDecodeError as exc:
                fail(f"{name} 第 {lineno} 行不是合法 JSON：{exc}")
    if not rows:
        fail("标注表为空")
    return rows


def validate(src, row, lineno):
    where = f"{src} 第 {lineno} 行 (id={row.get('id', '?')})"
    for key in FIELDS:
        if key not in row:
            fail(f"{where} 缺字段 {key}")
    if row["answer"] not in LABELS:
        fail(f"{where} answer={row['answer']!r} 不在五类 {sorted(LABELS)} 内")
    if not str(row["reason"]).strip():
        fail(f"{where} reason 为空——没有判案理由的标注不得进入训练集")
    if row["stage"] != "awaiting_confirm":
        fail(f"{where} stage 只允许 awaiting_confirm（本阶段只收集等待确认轮）")
    if not isinstance(row["draft"], dict):
        fail(f"{where} draft 必须是对象，实得 {type(row['draft']).__name__}")
    missing = DRAFT_KEYS - set(row["draft"])
    if missing:
        fail(f"{where} draft 缺必填字段 {sorted(missing)}")
    candidates = row["candidates"]
    if (not isinstance(candidates, list) or not candidates
            or not all(isinstance(c, str) and c.strip() for c in candidates)):
        fail(f"{where} candidates 必须是非空字符串列表")
    if not str(row["latest"]).strip():
        fail(f"{where} latest 为空")


def to_state(row, squash=False):
    """拼装状态对象。squash=True 时压掉 latest 全部空白，用于同源查重指纹。"""
    latest = row["latest"]
    if squash:
        latest = "".join(str(latest).split())
    return {"stage": row["stage"], **row["draft"],
            "candidates": row["candidates"], "latest": latest}


def main():
    rows = load_annotations()
    mapping = json.loads((V1 / "group_split.json").read_text(encoding="utf-8-sig"))
    for group, split in mapping.items():
        if split not in SPLITS:
            fail(f"group_split.json：组 {group!r} 的集合名 {split!r} 不在 {SPLITS} 内")

    # 逐行校验 + 不变量 1（id 唯一）+ 显式分配检查（拒绝"默认进训练"）
    seen_ids = {}
    for src, lineno, row in rows:
        validate(src, row, lineno)
        if row["id"] in seen_ids:
            fail(f"id 重复：{row['id']}（{seen_ids[row['id']]} 与 {src} 第 {lineno} 行）")
        seen_ids[row["id"]] = f"{src} 第 {lineno} 行"
        if row["group"] not in mapping:
            fail(f"{src} 第 {lineno} 行的组 {row['group']!r} 未在 group_split.json 显式分配集合")

    exported = {split: [] for split in SPLITS}
    raws = {split: [] for split in SPLITS}
    for _, _, row in rows:            # rows 的元素是 (文件名, 行号, 字典)，解包取字典
        split = mapping[row["group"]]
        raws[split].append(row)
        state = to_state(row)
        exported[split].append({"id": row["id"], "group": row["group"], "system": SYSTEM,
                                "input": json.dumps(state, ensure_ascii=False),
                                "answer": row["answer"]})

    # 不变量 5：组不跨集合（按构造恒真，显式断言防将来改动破坏）
    group_sets = [{r["group"] for r in exported[split]} for split in SPLITS]
    for i, j in ((0, 1), (0, 2), (1, 2)):
        overlap = group_sets[i] & group_sets[j]
        if overlap:
            fail(f"组跨集合：{sorted(overlap)} 同时出现在 {SPLITS[i]} 与 {SPLITS[j]}")

    # 不变量 6：同源输入不跨集合；同集合内重复只提醒（多半该合并进同组）
    seen_fp, repeats = {}, []
    for split in SPLITS:
        for row in raws[split]:
            fp = json.dumps(to_state(row, squash=True), ensure_ascii=False, sort_keys=True)
            if fp in seen_fp:
                first_split, first_id = seen_fp[fp]
                if first_split != split:
                    fail(f"同源输入跨集合：{row['id']}（{split}）与 {first_id}（{first_split}）"
                         f"——同一句话换了集合，评测将虚高")
                repeats.append(f"{row['id']} 与 {first_id} 在 {split} 内输入重复")
            seen_fp[fp] = (split, row["id"])

    for split in SPLITS:
        if not exported[split]:
            fail(f"{split} 集合为 0 条——group_split.json 分配失衡")

    for split in SPLITS:
        with (V1 / f"{split}.jsonl").open("x", encoding="utf-8") as output:
            for item in exported[split]:
                output.write(json.dumps(item, ensure_ascii=False) + "\n")
        labels = Counter(item["answer"] for item in exported[split])
        non_confirm = len(exported[split]) - labels.get("confirm", 0)
        groups = len(group_sets[SPLITS.index(split)])
        print(f"{split}: {len(exported[split])} 条 / {groups} 组 / "
              f"标签 {dict(sorted(labels.items()))} / 非确认(误确认分母) {non_confirm}")
    if repeats:
        print("[提醒] 同一集合内存在重复输入：")
        for line in repeats:
            print("  -", line)
    print("导出完成：data/v1/train.jsonl / valid.jsonl / test.jsonl")


if __name__ == "__main__":
    main()
