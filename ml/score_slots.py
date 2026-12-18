"""score_slots.py —— slots 评测（文档 §6.3 四指标）

  解析成功率   = json.loads 直接成功的行 / 全部行（严格：不提取、不容错）
  完全匹配率   = 解析结果 == gold answer（多键/少键/类型不同都算错）的行 / 全部行
  逐字段准确   = gold ∪ pred 键集合上逐键比对正确的个数 / 键总数
  未要求字段误改 = pred 含 gold 之外键的行 / 成功解析行

用法：py -3.11 score_slots.py data/slots/valid.jsonl runs/slots-tuned/pred.jsonl
"""
import argparse
import json
from pathlib import Path

ALLOWED = {"date", "start_time", "end_time", "people", "lab_preference"}
MISSING = object()


def load_gold(path):
    rows = [json.loads(line) for line
            in Path(path).read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("gold 空文件或重复 id")
    out = {}
    for r in rows:
        ans = json.loads(r["answer"])
        if not isinstance(ans, dict) or not set(ans) <= ALLOWED:
            raise ValueError(f"gold answer 非法：{r['id']}")
        out[r["id"]] = ans
    return out


def load_pred(path):
    rows = [json.loads(line) for line
            in Path(path).read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("pred 空文件或重复 id")
    return {r["id"]: r["raw"].strip() for r in rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("gold")
    parser.add_argument("pred")
    args = parser.parse_args()
    gold, raw = load_gold(args.gold), load_pred(args.pred)
    if set(gold) != set(raw):
        raise ValueError("预测与标准答案的 id 不一致")

    parsed, parse_fail = {}, []
    for i, text in raw.items():
        try:
            obj = json.loads(text)
            if not isinstance(obj, dict):
                raise ValueError("不是对象")
            parsed[i] = obj
        except (json.JSONDecodeError, ValueError):
            parse_fail.append(i)

    exact = sum(1 for i in gold if i in parsed and parsed[i] == gold[i])
    fields_total = fields_ok = extra_rows = 0
    errors = []
    for i, g in gold.items():
        p = parsed.get(i)
        if p is None:
            errors.append(f"{i} 解析失败：{raw[i][:40]!r}")
            continue
        for k in set(g) | set(p):
            fields_total += 1
            if p.get(k, MISSING) == g.get(k, MISSING):
                fields_ok += 1
        if not set(p) <= set(g):
            extra_rows += 1
        if p != g:
            errors.append(f"{i} 期望 {json.dumps(g, ensure_ascii=False)} "
                          f"实际 {json.dumps(p, ensure_ascii=False)}")

    n = len(gold)
    print(f"解析成功 {len(parsed)}/{n}，完全匹配 {exact}/{n}")
    if fields_total:
        print(f"逐字段准确 {fields_ok}/{fields_total}")
    print(f"未要求字段误改 {extra_rows}/{len(parsed)}（按成功解析行计）")
    for e in errors[:10]:
        print(" ", e)
    if len(errors) > 10:
        print(f"  …其余 {len(errors) - 10} 条略")


if __name__ == "__main__":
    main()
