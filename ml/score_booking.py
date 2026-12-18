import argparse
import json
from pathlib import Path

ALLOWED = {"confirm", "modify", "cancel_draft", "ask", "unclear"}


def load(path):
    rows = [json.loads(line) for line in Path(path).read_text(
        encoding="utf-8-sig").splitlines() if line.strip()]
    if not rows or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("空文件或重复 id")
    return {row["id"]: row for row in rows}


def evaluate(gold, predictions):
    if set(gold) != set(predictions):
        raise ValueError("预测与标准答案的 id 不一致")
    correct = valid = false_confirm = negatives = 0
    for key, row in gold.items():
        label = row["answer"]
        if label not in ALLOWED:
            raise ValueError(key)
        guess = predictions[key]["raw"].strip()
        correct += guess == label
        valid += guess in ALLOWED
        negatives += label != "confirm"
        false_confirm += label != "confirm" and guess == "confirm"
        if guess != label:
            print(key, "期望", label, "实际", repr(guess))
    print(f"严格正确 {correct}/{len(gold)}，格式合格 {valid}/{len(gold)}")
    print("误确认", f"{false_confirm}/{negatives}" if negatives else "不适用")
    return correct, valid, false_confirm, negatives


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("gold")
    parser.add_argument("pred")
    args = parser.parse_args()
    evaluate(load(args.gold), load(args.pred))
