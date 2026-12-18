"""test_confirm_gate.py —— 确认门槛回归测试（文档 §7.5 复核路径：断言创建服务调用次数为 0）

运行（server 目录，lab-booking venv）：
  $env:PYTHONPATH='.'; python scripts/test_confirm_gate.py

用例 1（回归）：用户说"第二个可以，但先别提交"，即使意图层误判 confirm，
   create_reservation 节点必须把创建服务调用次数挡在 0。
用例 2（正对照）："第一个可以，提交吧" 应恰好调用创建服务 1 次。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agent.graph import create_reservation, CONFIRM_NEGATION  # noqa: E402


class StubService:
    def __init__(self):
        self.calls = []

    def create(self, db, **kwargs):
        self.calls.append(kwargs)
        return type("R", (), {"id": 99})()


class StubMessage:
    def __init__(self, content):
        self.content = content


def make_state(latest):
    return {"messages": [StubMessage(latest)], "awaiting_confirm": True, "user_id": 1,
            "booking": {"date": "2027-01-08", "start_time": "14:00", "end_time": "16:00",
                        "people": 4, "lab_preference": ""},
            "candidates": [{"id": 3, "name": "理化检测室"}, {"id": 4, "name": "免疫检测室"}],
            "proposal": "1. 理化检测室｜2. 免疫检测室"}


def run_case(latest, expect_calls, label):
    import app.agent.graph as graph
    stub = StubService()
    original = graph.reservation_service
    graph.reservation_service = stub
    try:
        result = create_reservation(make_state(latest))
    finally:
        graph.reservation_service = original
    calls = len(stub.calls)
    reply = result["messages"][-1].content
    ok = calls == expect_calls
    print(f"[{'PASS' if ok else 'FAIL'}] {label}: 话={latest!r} 创建调用={calls}（期望 {expect_calls}）回复={reply[:40]}")
    return ok


def main():
    cases = [
        ("第二个可以，但先别提交", 0, "回归：影子演示实拍过的误提交必须为 0"),
        ("先别动，我想想", 0, "否定变体：先别"),
        ("暂不提交，人数再看看", 0, "否定变体：暂不提交"),
        ("第一个可以，提交吧", 1, "正对照：明确提交应通过门槛"),
        ("我授权现在提交这份申请", 1, "正对照：授权提交"),
    ]
    results = [run_case(latest, expect, label) for latest, expect, label in cases]
    assert all(word in " ".join(CONFIRM_NEGATION) for word in ("别提交", "先别")), "否定词表完整性"
    print("确认门槛回归测试", "全部通过 ✅" if all(results) else "存在失败 ❌")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
