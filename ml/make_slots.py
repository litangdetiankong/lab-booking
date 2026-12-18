"""make_slots.py —— 生成参数抽取（slots）数据：data/slots/{train,valid}.jsonl（文档 §6）

要点：
  输入 = 模拟当前日期 + 原草稿 + 最新一句（固定时区 Asia/Shanghai，日期 YYYY-MM-DD，时间 HH:MM）
  answer = 仅变更字段的 JSON：缺省=保持不变，null=清除 lab_preference
  样本类型（§6 要求全覆盖）：单字段 / 多字段 / 保持不变 / 跨日（相对日期） / 冲突改期 / 明确删除偏好
  自检：answer 可解析、键 ⊆ 允许集、people 正整数、start<end、变更行确实变更、文件内指纹无重复
"""
import json
import random
import re
from datetime import date, timedelta
from pathlib import Path

random.seed(42)
BASE = Path(__file__).resolve().parent
OUT = BASE / "data" / "slots"

SYSTEM = ("只输出本轮修改的预约字段组成的 JSON 对象，不补全未提及字段。"
          "允许的字段仅限：date、start_time、end_time、people、lab_preference；"
          "lab_preference 用 null 表示清除，未提及字段一律不输出。")
TODAY = date(2027, 1, 4)
ALLOWED = {"date", "start_time", "end_time", "people", "lab_preference"}
LABS = ["理化检测室", "免疫检测室", "分子检测室", "细胞培养室"]
TIMES = [("08:00", "10:00"), ("09:00", "11:00"), ("10:00", "12:00"),
         ("14:00", "16:00"), ("15:00", "17:00"), ("16:00", "18:00"), ("18:00", "20:00")]
DATE_POOL = ["2027-01-08", "2027-01-09", "2027-01-12", "2027-01-15", "2027-01-19", "2027-01-21"]
RELATIVE = {"明天": TODAY + timedelta(days=1), "后天": TODAY + timedelta(days=2),
            "大后天": TODAY + timedelta(days=3), "下周一": date(2027, 1, 11),
            "下周二": date(2027, 1, 12), "下周三": date(2027, 1, 13),
            "下周四": date(2027, 1, 14), "这周六": date(2027, 1, 9)}
QUOTAS = {"date-explicit": (35, 7), "date-relative": (45, 9), "time": (40, 9),
          "people": (40, 8), "pref-change": (35, 6), "multi": (50, 10),
          "keep": (20, 4), "delete": (20, 4), "conflict": (15, 3)}
EXPECTED = {"train": 300, "valid": 60}   # 算术验证进脚本：配额求和必须等于目标，不靠心算


def fail(msg):
    raise SystemExit(f"[生成中止] {msg}")


def cn_date(d):
    return f"{d.month}月{d.day}日"


def gen_draft():
    start, end = random.choice(TIMES)
    draft = {"date": random.choice(DATE_POOL), "start_time": start, "end_time": end,
             "people": random.randint(2, 8)}
    if random.random() < 0.6:
        draft["lab_preference"] = random.choice(LABS)
    return draft


def build_input(draft, latest):
    seg = (f"现有预约为{cn_date(date.fromisoformat(draft['date']))}"
           f"{draft['start_time']}至{draft['end_time']}，{draft['people']}人")
    if draft.get("lab_preference"):
        seg += f"，偏好{draft['lab_preference']}"
    return f"今天是{cn_date(TODAY)}。{seg}。用户：{latest}"


def ser_answer(ans):
    return json.dumps(ans, ensure_ascii=False, separators=(",", ":"))


def row_people(draft):
    n = random.choice([x for x in range(2, 9) if x != draft["people"]])
    tmpl = random.choice(["人数改成{n}人", "人数改为{n}位", "改成{n}个人",
                          "我们一共{n}个人", "人数变为{n}人", "按{n}个人算"])
    return tmpl.format(n=n), {"people": n}


def row_time(draft):
    s, e = random.choice([t for t in TIMES if t != (draft["start_time"], draft["end_time"])])
    tmpl = random.choice(["时间改到{s}到{e}", "时间换成{s}至{e}", "改到{s}开始、{e}结束",
                          "时间调整为{s}至{e}", "时间改成{s}到{e}"])
    return tmpl.format(s=s, e=e), {"start_time": s, "end_time": e}


def row_date_explicit(draft):
    d = random.choice([x for x in DATE_POOL if x != draft["date"]])
    dc = cn_date(date.fromisoformat(d))
    tmpl = random.choice(["日期改到{dc}", "改到{dc}那天", "日期换成{dc}",
                          "改约{dc}", "日期定为{dc}", "把日期改到{dc}"])
    return tmpl.format(dc=dc), {"date": d}


def row_date_relative(draft):
    items = [(k, v) for k, v in RELATIVE.items() if v.isoformat() != draft["date"]]
    phrase, d = random.choice(items)
    tmpl = random.choice(["改到{ph}", "那就{ph}吧", "{ph}", "挪到{ph}", "定在{ph}",
                          "{ph}可以吗", "改成{ph}", "约{ph}"])
    return tmpl.format(ph=phrase), {"date": d.isoformat()}


def row_pref_change(draft):
    lab = random.choice([x for x in LABS if x != draft.get("lab_preference")])
    tmpl = random.choice(["换成{lab}", "改约{lab}", "还是{lab}吧", "要{lab}", "换到{lab}", "改到{lab}"])
    return tmpl.format(lab=lab), {"lab_preference": lab}


def row_multi(draft):
    kinds = random.sample(["people", "time", "date", "pref"], 2)
    ans, parts = {}, []
    for kind in kinds:
        if kind == "people":
            n = random.choice([x for x in range(2, 9) if x != draft["people"]])
            ans["people"] = n
            parts.append(random.choice(["人数改成{n}人", "人数改为{n}位", "{n}个人"]).format(n=n))
        elif kind == "time":
            s, e = random.choice([t for t in TIMES if t != (draft["start_time"], draft["end_time"])])
            ans["start_time"], ans["end_time"] = s, e
            parts.append(random.choice(["时间改到{s}到{e}", "时间换成{s}至{e}"]).format(s=s, e=e))
        elif kind == "date":
            d = random.choice([x for x in DATE_POOL if x != draft["date"]])
            ans["date"] = d
            parts.append(random.choice(["日期改到{dc}", "改约{dc}"]).format(dc=cn_date(date.fromisoformat(d))))
        else:
            lab = random.choice([x for x in LABS if x != draft.get("lab_preference")])
            ans["lab_preference"] = lab
            parts.append(random.choice(["换成{lab}", "改到{lab}"]).format(lab=lab))
    return "，".join(parts), ans


def row_keep(draft):
    return random.choice(["都可以，就按现在的安排", "没有要改的", "就按原计划",
                          "不用改", "维持原样", "这些都不用动"]), {}


def row_delete(draft):
    if not draft.get("lab_preference"):
        draft["lab_preference"] = random.choice(LABS)   # 删除偏好必须有偏好在前
    tmpl = random.choice(["不要限定实验室了", "实验室随便，把偏好去掉", "哪间都行，清除偏好",
                          "不指定检测室了", "偏好去掉，都可以", "别限定{lab}了，随便哪间"])
    return tmpl.format(lab=draft["lab_preference"]), {"lab_preference": None}


def row_conflict(draft):
    s, e = random.choice([t for t in TIMES if t != (draft["start_time"], draft["end_time"])])
    tmpl = random.choice(["那个时段被占了，改到{s}到{e}", "系统提示冲突，换成{s}至{e}",
                          "时间段冲突了，改成{s}到{e}", "预约冲突，那改到{s}开始{e}结束"])
    return tmpl.format(s=s, e=e), {"start_time": s, "end_time": e}


BUILDERS = {"people": row_people, "time": row_time, "date-explicit": row_date_explicit,
            "date-relative": row_date_relative, "pref-change": row_pref_change,
            "multi": row_multi, "keep": row_keep, "delete": row_delete, "conflict": row_conflict}


def check_row(row, draft, family):
    ans = json.loads(row["answer"])
    if not isinstance(ans, dict):
        fail(f"{row['id']} answer 不是 JSON 对象")
    if not set(ans) <= ALLOWED:
        fail(f"{row['id']} answer 含未允许字段：{set(ans) - ALLOWED}")
    if "people" in ans and (not isinstance(ans["people"], int) or ans["people"] < 1):
        fail(f"{row['id']} people 必须是正整数")
    if "date" in ans and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", ans["date"]):
        fail(f"{row['id']} date 格式错")
    if ("start_time" in ans) != ("end_time" in ans):
        fail(f"{row['id']} 时间必须成对变更")
    if "start_time" in ans and ans["start_time"] >= ans["end_time"]:
        fail(f"{row['id']} start_time 必须 < end_time")
    for k, v in ans.items():
        if v is None and k != "lab_preference":
            fail(f"{row['id']} 仅 lab_preference 允许 null")
    if family == "keep" and ans != {}:
        fail(f"{row['id']} keep 行 answer 必须为空对象")
    if family == "delete" and ans != {"lab_preference": None}:
        expect = json.dumps({"lab_preference": None}, ensure_ascii=False)
        fail(f"{row['id']} delete 行 answer 必须是 {expect}")
    if family not in ("keep", "delete"):
        if ans == {}:
            fail(f"{row['id']} 变更行 answer 为空")
        if "people" in ans and ans["people"] == draft["people"]:
            fail(f"{row['id']} people 未变更")
        if "date" in ans and ans["date"] == draft["date"]:
            fail(f"{row['id']} date 未变更")
        if "lab_preference" in ans and ans["lab_preference"] == draft.get("lab_preference"):
            fail(f"{row['id']} lab_preference 未变更")


def fingerprint(row):
    return json.dumps({"input": row["input"], "answer": row["answer"]},
                      ensure_ascii=False, sort_keys=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    id_n = 0
    for split, idx in (("train", 0), ("valid", 1)):
        rows, seen_fp = [], set()
        for family, counts in QUOTAS.items():
            n = counts[idx]
            builder = BUILDERS[family]
            for i in range(n):
                id_n += 1
                row = fp = None
                for attempt in range(60):   # 撞重重摇状态与句式，不中止整批
                    draft = gen_draft()
                    latest, ans = builder(draft)
                    candidate = {"id": f"slot-{id_n:04d}",
                                 "group": f"{family}-{'t' if split == 'train' else 'v'}{i % 2 + 1:02d}",
                                 "system": SYSTEM, "input": build_input(draft, latest),
                                 "answer": ser_answer(ans)}
                    fp = fingerprint(candidate)
                    if fp not in seen_fp:
                        row = candidate
                        break
                if row is None:
                    fail(f"{family}（{split}）第 {i} 行重试 60 次仍重复——状态空间太小")
                check_row(row, draft, family)
                seen_fp.add(fp)
                rows.append(row)
        if len(rows) != EXPECTED[split]:
            fail(f"{split} 生成 {len(rows)} 行，预期 {EXPECTED[split]}——QUOTAS 求和有误")
        with (OUT / f"{split}.jsonl").open("x", encoding="utf-8") as output:
            for r in rows:
                output.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(split, len(rows))


if __name__ == "__main__":
    main()
