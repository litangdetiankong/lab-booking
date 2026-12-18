import json
from pathlib import Path

SYSTEM = ("你是预约助手的意图判断器，只判断当前候选确认轮。"
          "只输出 confirm、modify、cancel_draft、ask、unclear 之一。"
          "只有明确同意提交当前预约且未改条件时才是 confirm。"
          "变更条件是 modify；放弃本次草稿是 cancel_draft；提问是 ask；其余为 unclear。")
CASES = {
    "train": {
        "confirm": ["确认提交第一个", "就第一间，帮我提交申请", "第二间，请正式提交"],
        "modify": ["换成上午十点到十二点", "人数改成三人", "日期改为后天"],
        "cancel_draft": ["这次不约了", "算了，放弃本次申请", "不要继续这次预约了"],
        "ask": ["第二间有几台仪器？", "需要提前多久申请？", "第一间最多容纳多少人？"],
        "unclear": ["我想想", "先别提交", "第一个看着可以，但先等等"],
    },
    "valid": {
        "confirm": ["请把第二间这份申请发给管理员审核"],
        "modify": ["原来那四个人又多来了一位，按五人找"],
        "cancel_draft": ["今天这份草稿作废吧"],
        "ask": ["如果没审核通过，还可以申请吗？"],
        "unclear": ["第二个可以，暂时不要提交"],
    },
    "test": {
        "confirm": ["我授权现在提交第一间的预约申请"],
        "modify": ["下午的安排挪到下周一同一时间"],
        "cancel_draft": ["这回决定不去了，把草稿清掉"],
        "ask": ["第二间和第一间有什么不同？"],
        "unclear": ["选第一间只是备选，别下单"],
    }
}


def build(split):
    rows = []
    for label, phrases in CASES[split].items():
        for phrase in phrases:
            key = f"{split}-{len(rows):03d}"
            state = {"stage": "awaiting_confirm", "date": "2027-01-08",
                     "start_time": "14:00", "end_time": "16:00", "people": 4,
                     "candidates": ["理化检测室", "免疫检测室"], "latest": phrase}
            rows.append({"id": key, "group": key, "system": SYSTEM,
                         "input": json.dumps(state, ensure_ascii=False), "answer": label})
    return rows


if __name__ == "__main__":
    folder = Path("data/demo")
    folder.mkdir(parents=True, exist_ok=True)
    for split in CASES:
        rows = build(split)
        with (folder / f"{split}.jsonl").open("x", encoding="utf-8") as output:
            for row in rows:
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(split, len(rows))
