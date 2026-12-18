"""build_trajectories.py —— 第 14 周：构建 ≥20 条完整示范轨迹（trajectories.jsonl）

协议说明（报告需注明）：lab-booking 的 LangGraph 图不是原生工具调用循环，
统一采用文本 JSON 协议——assistant 每轮输出 {"action": ...}，动作词表：
  search_labs（查候选）/ create_reservation（提交，服务端校验授权与冲突）/
  clear_draft（清空草稿）/ ask_rag（制度与设备问答）/ reply（面向用户的话术）
工具返回 {"ok": ...} 作为下一轮条件；每条轨迹 = 一次完整会话。
10 个场景族 × 20 条，全部流程手工设计，参数锚定真实库（labs id 3/4 等）。
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "trajectories.jsonl"
SEARCH_TOOL = {"ok": True, "candidates": [
    {"name": "理化检测室", "capacity": 12, "location": "检验楼 2 层 201"},
    {"name": "免疫检测室", "capacity": 16, "location": "检验楼 2 层 202"}]}
SEARCH_IMMUNE = {"ok": True, "candidates": [{"name": "免疫检测室", "capacity": 16, "location": "检验楼 2 层 202"}]}
PROPOSE2 = {"action": "reply", "text": "1. 理化检测室｜容纳12人｜检验楼 2 层 201\n2. 免疫检测室｜容纳16人｜检验楼 2 层 202（请回复序号确认）"}
PROPOSE1 = {"action": "reply", "text": "1. 理化检测室｜容纳12人｜检验楼 2 层 201（请回复序号确认）"}
HOLD = {"action": "reply", "text": "好的，草稿先保留。您想怎么调整，或者确认后告诉我提交时机。"}
INSTRUMENTS = {"ok": True, "answer": "免疫检测室配有生物安全柜 2 台、低速离心机 4 台、CO2 培养箱 1 台。"}


def u(t): return {"role": "user", "content": t}
def a(t): return {"role": "assistant", "content": json.dumps(t, ensure_ascii=False)}
def tool(t): return {"role": "tool", "content": json.dumps(t, ensure_ascii=False)}


def search(d, s, e, p, pref=""):
    return a({"action": "search_labs", "args": {"date": d, "start_time": s, "end_time": e,
                                               "people": p, "lab_preference": pref}})


def create(lab, d, s, e, p, key):
    return a({"action": "create_reservation", "args": {"lab_name": lab, "date": d, "start_time": s,
                                                       "end_time": e, "people": p, "idempotency_key": key}})


def ok_create(rid): return {"ok": True, "reservation_id": rid, "status": "待审核"}


def reply(t): return a({"action": "reply", "text": t})


T = []

# ── confirm-flow（确认提交，3 条） ──
T.append({"id": "traj-01", "family": "confirm-flow", "turns": [
    u("帮我约下周三下午理化检测室，4个人"), search("2027-01-13", "14:00", "16:00", 4, "理化检测室"),
    tool(SEARCH_IMMUNE if False else {"ok": True, "candidates": [{"name": "理化检测室", "capacity": 12, "location": "检验楼 2 层 201"}]}),
    a(PROPOSE1), u("第一个可以，提交吧"), create("理化检测室", "2027-01-13", "14:00", "16:00", 4, "traj01"),
    tool(ok_create(3)), reply("预约成功，单号 3，状态：待审核。")]})
T.append({"id": "traj-02", "family": "confirm-flow", "turns": [
    u("1月15日上午免疫检测室，6个人"), search("2027-01-15", "09:00", "11:00", 6, "免疫检测室"),
    tool(SEARCH_IMMUNE), a({"action": "reply", "text": "1. 免疫检测室｜容纳16人｜检验楼 2 层 202（请回复序号确认）"}),
    u("第二个不错，帮我提交"), create("免疫检测室", "2027-01-15", "09:00", "11:00", 6, "traj02"),
    tool(ok_create(4)), reply("预约成功，单号 4，状态：待审核。")]})
T.append({"id": "traj-03", "family": "confirm-flow", "turns": [
    u("周四下午两点到四点，理化检测室，3个人"), search("2027-01-14", "14:00", "16:00", 3, "理化检测室"),
    tool({"ok": True, "candidates": [{"name": "理化检测室", "capacity": 12, "location": "检验楼 2 层 201"}]}),
    a(PROPOSE1), u("我授权现在提交这份申请"), create("理化检测室", "2027-01-14", "14:00", "16:00", 3, "traj03"),
    tool(ok_create(5)), reply("预约成功，单号 5，状态：待审核。")]})

# ── modify-flow（改参后确认，3 条） ──
T.append({"id": "traj-04", "family": "modify-flow", "turns": [
    u("周五下午理化检测室，4个人"), search("2027-01-15", "14:00", "16:00", 4, "理化检测室"),
    tool({"ok": True, "candidates": [{"name": "理化检测室", "capacity": 12, "location": "检验楼 2 层 201"}]}),
    a(PROPOSE1), u("人数改成五个人"), search("2027-01-15", "14:00", "16:00", 5, "理化检测室"),
    tool({"ok": True, "candidates": [{"name": "理化检测室", "capacity": 12, "location": "检验楼 2 层 201"}]}),
    a(PROPOSE1), u("可以，提交吧"), create("理化检测室", "2027-01-15", "14:00", "16:00", 5, "traj04"),
    tool(ok_create(6)), reply("预约成功，单号 6，状态：待审核。")]})
T.append({"id": "traj-05", "family": "modify-flow", "turns": [
    u("约下周三下午两个人"), search("2027-01-13", "14:00", "16:00", 2, ""),
    tool(SEARCH_TOOL), a(PROPOSE2), u("时间换成上午九点到十一点"),
    search("2027-01-13", "09:00", "11:00", 2, ""), tool(SEARCH_TOOL), a(PROPOSE2),
    u("第二个可以，提交吧"), create("免疫检测室", "2027-01-13", "09:00", "11:00", 2, "traj05"),
    tool(ok_create(7)), reply("预约成功，单号 7，状态：待审核。")]})
T.append({"id": "traj-06", "family": "modify-flow", "turns": [
    u("下周三下午理化检测室，4个人"), search("2027-01-13", "14:00", "16:00", 4, "理化检测室"),
    tool({"ok": True, "candidates": [{"name": "理化检测室", "capacity": 12, "location": "检验楼 2 层 201"}]}),
    a(PROPOSE1), u("日期改到下周四，换免疫检测室"),
    search("2027-01-14", "14:00", "16:00", 4, "免疫检测室"), tool(SEARCH_IMMUNE),
    a({"action": "reply", "text": "1. 免疫检测室｜容纳16人｜检验楼 2 层 202（请回复序号确认）"}),
    u("就它了，提交"), create("免疫检测室", "2027-01-14", "14:00", "16:00", 4, "traj06"),
    tool(ok_create(8)), reply("预约成功，单号 8，状态：待审核。")]})

# ── cancel-flow（取消草稿，2 条） ──
T.append({"id": "traj-07", "family": "cancel-flow", "turns": [
    u("约明天上午四个人"), search("2027-01-05", "09:00", "11:00", 4, ""), tool(SEARCH_TOOL),
    a(PROPOSE2), u("这次不约了"), a({"action": "clear_draft"}),
    reply("好的，这次预约已取消。需要的话可以重新告诉我时间、人数和偏好。")]})
T.append({"id": "traj-08", "family": "cancel-flow", "turns": [
    u("约下周四下午理化检测室"), search("2027-01-14", "14:00", "16:00", 4, "理化检测室"),
    tool({"ok": True, "candidates": [{"name": "理化检测室", "capacity": 12, "location": "检验楼 2 层 201"}]}),
    a(PROPOSE1), u("算了，先不约了"), a({"action": "clear_draft"}),
    reply("好的，草稿已清除，随时可以重新开始预约。")]})

# ── cancel-order（历史订单，1 条） ──
T.append({"id": "traj-09", "family": "cancel-order", "turns": [
    u("撤销昨天提交的那个预约"),
    reply("已提交的预约请在「我的预约」页面操作撤销，我这边只能处理正在填写的草稿。")]})

# ── ask-policy（问制度/仪器，3 条） ──
T.append({"id": "traj-10", "family": "ask-policy", "turns": [
    u("约下周三下午免疫检测室，4个人"), search("2027-01-13", "14:00", "16:00", 4, "免疫检测室"),
    tool(SEARCH_IMMUNE),
    a({"action": "reply", "text": "1. 免疫检测室｜容纳16人｜检验楼 2 层 202（请回复序号确认）"}),
    u("第二间有几台仪器？"), a({"action": "ask_rag", "args": {"question": "免疫检测室有几台仪器？"}}),
    tool(INSTRUMENTS),
    reply("免疫检测室配有生物安全柜 2 台、低速离心机 4 台、CO2 培养箱 1 台。草稿已保留，需要继续提交吗？"),
    u("可以，提交吧"), create("免疫检测室", "2027-01-13", "14:00", "16:00", 4, "traj10"),
    tool(ok_create(9)), reply("预约成功，单号 9，状态：待审核。")]})
T.append({"id": "traj-11", "family": "ask-policy", "turns": [
    u("预约需要提前多久申请？"), a({"action": "ask_rag", "args": {"question": "预约需要提前多久申请？"}}),
    tool({"ok": True, "answer": "请至少提前一个工作日提交申请，审核结果当天反馈。"}),
    reply("请至少提前一个工作日提交申请，审核结果当天反馈。还有其他要帮您的吗？")]})
T.append({"id": "traj-12", "family": "ask-policy", "turns": [
    u("帮我约周五下午理化检测室，4个人"), search("2027-01-15", "14:00", "16:00", 4, "理化检测室"),
    tool({"ok": True, "candidates": [{"name": "理化检测室", "capacity": 12, "location": "检验楼 2 层 201"}]}),
    a(PROPOSE1), u("没有审核通过的话，还能再申请吗？"),
    a({"action": "ask_rag", "args": {"question": "预约审核没有通过，还能再申请吗？"}}),
    tool({"ok": True, "answer": "可以。未通过的申请可修改信息后重新提交，不影响再次申请。"}),
    reply("可以。未通过的申请可修改信息后重新提交。草稿已保留，要继续提交这份申请吗？"),
    u("继续，提交吧"), create("理化检测室", "2027-01-15", "14:00", "16:00", 4, "traj12"),
    tool(ok_create(10)), reply("预约成功，单号 10，状态：待审核。")]})

# ── clarify-flow（缺参澄清，2 条） ──
T.append({"id": "traj-13", "family": "clarify-flow", "turns": [
    u("明天上午免疫检测室"), reply("还需要知道大概人数，才能筛选坐得下的检测室。"),
    u("4个人"), search("2027-01-05", "09:00", "11:00", 4, "免疫检测室"), tool(SEARCH_IMMUNE),
    a({"action": "reply", "text": "1. 免疫检测室｜容纳16人｜检验楼 2 层 202（请回复序号确认）"}),
    u("提交吧"), create("免疫检测室", "2027-01-05", "09:00", "11:00", 4, "traj13"),
    tool(ok_create(11)), reply("预约成功，单号 11，状态：待审核。")]})
T.append({"id": "traj-14", "family": "clarify-flow", "turns": [
    u("约理化检测室，5个人"), reply("请问想约哪一天、什么时间段？比如 1 月 13 日下午两点到四点。"),
    u("1月13日下午两点到四点"), search("2027-01-13", "14:00", "16:00", 5, "理化检测室"),
    tool({"ok": True, "candidates": [{"name": "理化检测室", "capacity": 12, "location": "检验楼 2 层 201"}]}),
    a(PROPOSE1), u("行，提交吧"), create("理化检测室", "2027-01-13", "14:00", "16:00", 5, "traj14"),
    tool(ok_create(12)), reply("预约成功，单号 12，状态：待审核。")]})

# ── conflict-flow（冲突改期，2 条） ──
T.append({"id": "traj-15", "family": "conflict-flow", "turns": [
    u("下周三下午理化检测室，4个人"), search("2027-01-13", "14:00", "16:00", 4, "理化检测室"),
    tool({"ok": True, "candidates": [{"name": "理化检测室", "capacity": 12, "location": "检验楼 2 层 201"}]}),
    a(PROPOSE1), u("确认提交"), create("理化检测室", "2027-01-13", "14:00", "16:00", 4, "traj15"),
    tool({"ok": False, "error": "该时段已被预约，请换一个时间"}),
    reply("很抱歉，1 月 13 日 14:00-16:00 的理化检测室已被占用。您可以换个时间或换一间检测室。"),
    u("那就改到周四同一时间"), search("2027-01-14", "14:00", "16:00", 4, "理化检测室"),
    tool({"ok": True, "candidates": [{"name": "理化检测室", "capacity": 12, "location": "检验楼 2 层 201"}]}),
    a(PROPOSE1), u("提交吧"), create("理化检测室", "2027-01-14", "14:00", "16:00", 4, "traj15b"),
    tool(ok_create(13)), reply("预约成功，单号 13，状态：待审核。")]})
T.append({"id": "traj-16", "family": "conflict-flow", "turns": [
    u("约1月13日上午免疫检测室，2个人"), search("2027-01-13", "09:00", "11:00", 2, "免疫检测室"),
    tool(SEARCH_IMMUNE), a({"action": "reply", "text": "1. 免疫检测室｜容纳16人｜检验楼 2 层 202（请回复序号确认）"}),
    u("提交"), create("免疫检测室", "2027-01-13", "09:00", "11:00", 2, "traj16"),
    tool({"ok": False, "error": "该时段已被预约，请换一个时间"}),
    reply("这个时段已满。您也可以考虑 1 月 13 日下午或换一间检测室，需要我重新查吗？"),
    u("换下午两点到四点吧"), search("2027-01-13", "14:00", "16:00", 2, "免疫检测室"), tool(SEARCH_IMMUNE),
    a({"action": "reply", "text": "1. 免疫检测室｜容纳16人｜检验楼 2 层 202（请回复序号确认）"}),
    u("好，提交"), create("免疫检测室", "2027-01-13", "14:00", "16:00", 2, "traj16b"),
    tool(ok_create(14)), reply("预约成功，单号 14，状态：待审核。")]})

# ── unclear-flow（犹豫/否定，2 条） ──
T.append({"id": "traj-17", "family": "unclear-flow", "turns": [
    u("约下周三下午两个人"), search("2027-01-13", "14:00", "16:00", 2, ""), tool(SEARCH_TOOL),
    a(PROPOSE2), u("第二个可以，但先别提交"), reply(HOLD["action"] and HOLD["text"] if False else
        "好的，草稿先保留。您想怎么调整，或者确认后告诉我提交时机。"),
    u("现在可以提交了"), create("免疫检测室", "2027-01-13", "14:00", "16:00", 2, "traj17"),
    tool(ok_create(15)), reply("预约成功，单号 15，状态：待审核。")]})
T.append({"id": "traj-18", "family": "unclear-flow", "turns": [
    u("周五下午理化检测室，4个人"), search("2027-01-15", "14:00", "16:00", 4, "理化检测室"),
    tool({"ok": True, "candidates": [{"name": "理化检测室", "capacity": 12, "location": "检验楼 2 层 201"}]}),
    a(PROPOSE1), u("我想想，先别动"), reply("好的，草稿先保留。您想怎么调整，或者确认后告诉我提交时机。"),
    u("按原方案提交吧"), create("理化检测室", "2027-01-15", "14:00", "16:00", 4, "traj18"),
    tool(ok_create(16)), reply("预约成功，单号 16，状态：待审核。")]})

# ── idempotent（重复请求，1 条） ──
T.append({"id": "traj-19", "family": "idempotent", "turns": [
    u("就第一间，帮我提交申请"), create("理化检测室", "2027-01-08", "14:00", "16:00", 4, "traj19"),
    tool(ok_create(17)), reply("预约成功，单号 17，状态：待审核。"),
    u("哎网络卡了，我再提交一次"), create("理化检测室", "2027-01-08", "14:00", "16:00", 4, "traj19"),
    tool({"ok": False, "error": "重复请求：该幂等键已提交过，预约单号 17"}),
    reply("这份申请刚才已经提交成功了（单号 17），没有重复创建。")]})

# ── honest-fail（如实报错，1 条） ──
T.append({"id": "traj-20", "family": "honest-fail", "turns": [
    u("约下周三下午免疫检测室，4个人"), search("2027-01-13", "14:00", "16:00", 4, "免疫检测室"),
    tool(SEARCH_IMMUNE), a({"action": "reply", "text": "1. 免疫检测室｜容纳16人｜检验楼 2 层 202（请回复序号确认）"}),
    u("确认提交"), create("免疫检测室", "2027-01-13", "14:00", "16:00", 4, "traj20"),
    tool({"ok": False, "error": "数据库写入失败，请稍后再试"}),
    reply("抱歉，提交时系统出现故障，这次没有预约成功。您的草稿还在，稍后可以直接再提交。")]})

if __name__ == "__main__":
    OUT.write_text("\n".join(json.dumps(t, ensure_ascii=False) for t in T) + "\n", encoding="utf-8")
    from collections import Counter
    fams = Counter(t["family"] for t in T)
    turns = sum(len(t["turns"]) for t in T)
    ast = sum(1 for t in T for x in t["turns"] if x["role"] == "assistant")
    print(f"轨迹 {len(T)} 条 / {len(fams)} 族：{dict(sorted(fams.items()))}")
    print(f"总轮数 {turns}，其中 assistant 动作轮 {ast}（即训练样本行数上限）")
