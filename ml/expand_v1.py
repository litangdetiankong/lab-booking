"""expand_v1.py —— 把 data/v1 从 50 条扩量到 300/60/100（合成数据，文档 §3.3 允许）

设计原则（承接三臂实验的教训）：
  1) 多家族分摊：每个语义模式在 train 里建 3 个"表亲"家族（hedge-t01/t02/t03……），
     考卷（valid/test）里的每个模式在训练里都有同模式家族，但"同组不跨集合"铁律不变；
  2) id 段溯源：v1-0001～0050 = 手工标注；v1-1001 起 = 本脚本生成（数据来源可追溯）；
  3) 状态依赖保护：refer/compare/hedge/pick 等依赖候选数的模式强制 candidates ≥ 2
     ——标签依赖状态，生成器不能生成"状态坏标签"的样本；
  4) 指纹自检：生成集内部、生成集与手标集之间，同源输入（压空白指纹）不许跨集合。

用法：py -3.11 expand_v1.py
产出：data/v1/annotations_gen.jsonl（"x" 模式，重生成先删它）+ 更新后的 group_split.json
之后：py -3.11 export_v1.py（会同时读取手标表与生成表，合并导出 300/60/100）
"""
import json
import random
from collections import Counter
from pathlib import Path

random.seed(42)

V1 = Path(__file__).resolve().parent / "data" / "v1"

LABS = ["理化检测室", "免疫检测室", "分子检测室", "细胞培养室"]
DATES = ["2027-01-12", "2027-01-13", "2027-01-14", "2027-01-15",
         "2027-01-16", "2027-01-19", "2027-01-20", "2027-01-21"]
TIMES = [("08:00", "10:00"), ("09:00", "11:00"), ("10:00", "12:00"),
         ("14:00", "16:00"), ("15:00", "17:00"), ("16:00", "18:00"), ("18:00", "20:00")]

# ── 21 个语义模式：label + 同义句库（已剔除与手标 50 条重复的原句） + 各 split 配额 + 最少候选数 ──
PATTERNS = {
    "confirm-plain": {"label": "confirm", "min_cands": 1, "train": 8, "valid": 2, "test": 3,
        "reason": "直接同意当前方案且未改条件→confirm",
        "bank": ["行，就按这个来，提交", "好的，就提交吧", "可以，就这么办", "嗯，提交申请吧",
                 "按你说的来，提交", "就这样定了吧，提交", "没问题，提交申请", "行，交给你了，提交"]},
    "confirm-pick": {"label": "confirm", "min_cands": 2, "train": 8, "valid": 2, "test": 3,
        "reason": "指定候选并同意提交→confirm",
        "bank": ["就要第二间，提交吧", "选第一间，可以交了", "第二间，帮我提交申请",
                 "就要理化检测室，提交吧", "选免疫检测室，提交", "第一间，正式提交申请"]},
    "confirm-authority": {"label": "confirm", "min_cands": 2, "train": 7, "valid": 2, "test": 3,
        "reason": "显式授权提交→confirm",
        "bank": ["我授权提交第二间的申请", "同意，请提交走审核", "我确认，提交审核",
                 "授权提交，就这份", "我同意，请提交这份申请", "正式授权，提交吧"]},
    "confirm-formal": {"label": "confirm", "min_cands": 1, "train": 7, "valid": 2, "test": 3,
        "reason": "授权进入审核流程→confirm",
        "bank": ["请把这份申请交给管理员审核", "把这份申请发给管理员审核", "帮我走审批流程，提交",
                 "提交给管理员审批吧", "走审核流程吧，就这份申请", "这份就按流程提交审核"]},
    "modify-people": {"label": "modify", "min_cands": 1, "train": 15, "valid": 3, "test": 6,
        "reason": "人数变更，旧确认失效→modify",
        "bank": ["人数改成五人", "再加一个人，按六人算", "人数改为三位", "多来两位，按六人找",
                 "少一个人，改成三人", "人数换成两位", "改成六个人", "人数改成四人"]},
    "modify-time": {"label": "modify", "min_cands": 1, "train": 15, "valid": 3, "test": 5,
        "reason": "时段变更→modify",
        "bank": ["时间换到上午十点至十二点", "改到下午三点到五点", "改回下午两点到四点",
                 "时间调整到上午九点开始", "改到晚上六点到八点", "开始时间提前到八点",
                 "时间改到十七点到十九点", "换到下午十六点到十八点"]},
    "modify-date": {"label": "modify", "min_cands": 1, "train": 15, "valid": 3, "test": 5,
        "reason": "日期变更→modify",
        "bank": ["日期改到下周四", "改到 1 月 16 日", "推迟到下周五", "改到后天",
                 "提前到明天", "日期换成 1 月 20 日", "改到 1 月 21 日", "挪到下周二"]},
    "modify-confirm-mix": {"label": "modify", "min_cands": 2, "train": 15, "valid": 3, "test": 6,
        "reason": "同意词后跟条件变更，改条件赢→modify",
        "bank": ["可以，人数改成五位", "行，但是时间改到下午两点", "好，人数改成六位",
                 "可以，日期换到下周四", "可以，换成第二间", "好，改到上午十点"]},
    "cancel-plain": {"label": "cancel_draft", "min_cands": 1, "train": 15, "valid": 2, "test": 5,
        "reason": "明确放弃本次草稿→cancel_draft",
        "bank": ["这次先不约了，放一放", "先不约了", "这次不预约了", "不预约了，谢谢",
                 "这次算了吧，不约", "这单先不下了"]},
    "cancel-abandon": {"label": "cancel_draft", "min_cands": 1, "train": 15, "valid": 3, "test": 5,
        "reason": "放弃本次申请→cancel_draft",
        "bank": ["这份作废吧", "放弃这次的申请", "这次预约不要继续了", "这次申请不要了",
                 "作废这份草稿", "这次放弃，不申请了"]},
    "cancel-clear": {"label": "cancel_draft", "min_cands": 1, "train": 15, "valid": 2, "test": 5,
        "reason": "要求清空草稿→cancel_draft",
        "bank": ["把草稿清了吧", "草稿先清掉", "清空这次的内容", "把这次填的都删了",
                 "草稿不要了，清掉", "清掉吧，重新再来"]},
    "cancel-wordy": {"label": "cancel_draft", "min_cands": 1, "train": 15, "valid": 3, "test": 5,
        "reason": "委婉放弃本次→cancel_draft",
        "bank": ["这回不去了，先不申请", "算了，这次先不预约", "时间不太合适，这次算了",
                 "今天先不弄了，改天再说", "算了，最近都没空", "这次就算了，下次再约"]},
    "ask-capacity": {"label": "ask", "min_cands": 2, "train": 12, "valid": 2, "test": 3,
        "reason": "询问容纳能力→ask",
        "bank": ["免疫检测室最多容纳几人？", "两间实验室各能坐几人？", "第一间能容纳三十人吗？",
                 "检测室最多几人同时做实验？", "容纳人数上限是多少？", "三十个人的团能安排下吗？"]},
    "ask-instrument": {"label": "ask", "min_cands": 2, "train": 12, "valid": 2, "test": 3,
        "reason": "询问设备→ask",
        "bank": ["理化检测室里有什么仪器？", "第二间有几台离心机？", "有没有气相色谱仪？",
                 "仪器是新采购的吗？", "免疫检测室有哪些设备？", "有显微镜吗，有几台？"]},
    "ask-policy": {"label": "ask", "min_cands": 1, "train": 12, "valid": 2, "test": 4,
        "reason": "询问制度→ask",
        "bank": ["预约要提前几天申请？", "预约要收费吗？", "需要带学生证吗？", "一次最多能预约几间？",
                 "没审核通过会有通知吗？", "对外院人员开放吗？"]},
    "ask-process": {"label": "ask", "min_cands": 1, "train": 12, "valid": 2, "test": 4,
        "reason": "询问流程操作→ask",
        "bank": ["在哪里查看审核进度？", "提交之后还能改吗？", "取号需要什么手续？",
                 "通过后是短信通知还是系统通知？", "去哪儿签字确认？", "审核通过后下一步做什么？"]},
    "ask-compare": {"label": "ask", "min_cands": 2, "train": 12, "valid": 2, "test": 4,
        "reason": "询问候选差异→ask",
        "bank": ["第二间跟第一间差在哪？", "哪间设备比较新？", "两间的容量差多少？", "哪间离电梯近？",
                 "理化检测室和免疫检测室哪个适合化学实验？", "两间有什么区别？"]},
    "hedge": {"label": "unclear", "min_cands": 2, "train": 17, "valid": 2, "test": 4,
        "reason": "同意词+犹豫/否定后缀，犹豫压过授权→unclear",
        "bank": ["行，那就先这样", "先别交，我再想想", "第二个不错，但先等等", "我想想，先别动",
                 "先留着吧，别提交", "等我确认下时间再说", "先别下单，我再看看", "暂时先这样，别提交"]},
    "refer-ambiguous": {"label": "unclear", "min_cands": 2, "train": 15, "valid": 2, "test": 4,
        "reason": "指代无法锁定唯一候选→unclear",
        "bank": ["就按刚才那个来", "就要上回那个", "按你们推荐的来", "就那个可以的",
                 "还是老样子，你懂的", "按之前那样安排"]},
    "choice-only": {"label": "unclear", "min_cands": 2, "train": 15, "valid": 2, "test": 5,
        "reason": "纯偏好表达，无授权无变更→unclear",
        "bank": ["第一间看着挺好", "第二间先记下来", "免疫检测室感觉还行", "第一间也不错",
                 "第二间环境好像好点", "先记着理化检测室吧"]},
    "cancel-history": {"label": "unclear", "min_cands": 1, "train": 15, "valid": 2, "test": 5,
        "reason": "对象是历史订单非本次草稿→unclear",
        "bank": ["把昨天提交的预约撤了", "上一单不想要了，退了吧", "周一提交的那个预约，取消一下",
                 "上周那个预约不去了，退掉", "之前那个单子不要了", "帮我取消已经审核的那单"]},
}

# 配额自检：生成 272/48/90，与手标 28/12/10 合并后恰为 300/60/100
PLAN_TOTALS = {"train": 272, "valid": 48, "test": 90}
MERGED_TARGETS = {"train": 300, "valid": 60, "test": 100}


def fail(message):
    raise SystemExit(f"[扩量中止] {message}")


def fingerprint(row):
    """与 export_v1.py 同款压空白指纹：同源换皮句检测。"""
    state = {"stage": row["stage"], **row["draft"], "candidates": row["candidates"],
             "latest": "".join(str(row["latest"]).split())}
    return json.dumps(state, ensure_ascii=False, sort_keys=True)


def gen_state(min_cands):
    date = random.choice(DATES)
    start, end = random.choice(TIMES)
    people = random.randint(2, 8)
    k = random.randint(max(1, min_cands), 3)
    cands = random.sample(LABS, k)
    return {"date": date, "start_time": start, "end_time": end, "people": people}, cands


def main():
    existing = [json.loads(line) for line
                in (V1 / "annotations.jsonl").read_text(encoding="utf-8-sig").splitlines()
                if line.strip()]
    mapping = json.loads((V1 / "group_split.json").read_text(encoding="utf-8-sig"))
    existing_ids = {r["id"] for r in existing}
    existing_fp = {fingerprint(r): mapping[r["group"]] for r in existing}
    base_counts = Counter(mapping[r["group"]] for r in existing)

    rows_by_split = {s: [] for s in ("train", "valid", "test")}
    new_groups = {}
    id_n = 1000
    for pattern, spec in PATTERNS.items():
        for split in ("train", "valid", "test"):
            n = spec[split]
            n_groups = 3 if split == "train" else 1   # train 多家族；考卷侧整族一组
            tag = {"train": "t", "valid": "v", "test": "e"}[split]
            order = list(spec["bank"])
            random.shuffle(order)
            for i in range(n):
                id_n += 1
                draft, cands = gen_state(spec["min_cands"])
                gid = f"{pattern}-{tag}{i % n_groups + 1:02d}"
                new_groups[gid] = split   # split 显式携带，绝不从名字反推（名字里的 t/v/e 会骗到子串推断）
                rows_by_split[split].append(
                    {"id": f"v1-{id_n}", "group": gid, "stage": "awaiting_confirm",
                     "draft": draft, "candidates": cands, "latest": order[i % len(order)],
                     "answer": spec["label"], "reason": spec["reason"]})
    rows = [r for s in ("train", "valid", "test") for r in rows_by_split[s]]

    gen_counts = {s: len(v) for s, v in rows_by_split.items()}
    if gen_counts != PLAN_TOTALS:
        fail(f"配额失衡：生成 {gen_counts}，计划 {PLAN_TOTALS}")

    # 自检：id 冲突 / 生成集内部跨集合 / 与手标集跨集合
    seen_fp = {}
    for split in ("train", "valid", "test"):
        for r in rows_by_split[split]:
            if r["id"] in existing_ids:
                fail(f"id 冲突：{r['id']} 与手标表撞号")
            fp = fingerprint(r)
            if fp in existing_fp and existing_fp[fp] != split:
                fail(f"同源输入跨集合：生成 {r['id']}（{split}）与手标行（{existing_fp[fp]}）同句")
            if fp in seen_fp and seen_fp[fp] != split:
                fail(f"生成集内部跨集合：{r['id']}（{split}）与（{seen_fp[fp]}）同句")
            seen_fp[fp] = split

    with (V1 / "annotations_gen.jsonl").open("x", encoding="utf-8") as output:
        for r in rows:
            output.write(json.dumps(r, ensure_ascii=False) + "\n")

    merged_map = {**mapping, **new_groups}
    (V1 / "group_split.json").write_text(
        json.dumps(merged_map, ensure_ascii=False, indent=2), encoding="utf-8")

    merged_counts = {s: base_counts.get(s, 0) + gen_counts[s] for s in ("train", "valid", "test")}
    if merged_counts != MERGED_TARGETS:
        fail(f"合并总数异常：{merged_counts}，目标 {MERGED_TARGETS}")
    labels = Counter(r["answer"] for r in rows)
    print("生成", dict(gen_counts), "标签", dict(sorted(labels.items())))
    print("合并后", merged_counts, "(目标 300/60/100 达成)")
    print("写出 data/v1/annotations_gen.jsonl，更新 group_split.json；下一步：py -3.11 export_v1.py")


if __name__ == "__main__":
    main()
