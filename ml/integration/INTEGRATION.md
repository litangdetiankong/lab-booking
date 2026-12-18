# 影子接入改动清单（待学员过目后落地，落地目标 = 仓库根目录 server/）

原则：模型只提建议；影子分支**绝不执行**写工具；一切失败降级 unclear（追问，不提交）。

## 改动 1 ｜ server/app/core/config.py —— 追加三行

```python
BOOKING_INTENT_MODE: str = "legacy"          # legacy | shadow | local
BOOKING_INTENT_URL: str = "http://127.0.0.1:8101"
BOOKING_INTENT_TIMEOUT: float = 2.0
```

## 改动 2 ｜ 新文件 server/app/services/intent_client.py

全文见同目录 `intent_client.py`（httpx 已在 openai/langchain 依赖链中，`pip show httpx` 确认即可）。

## 改动 3 ｜ server/app/agent/graph.py —— 四小步

**3a.** 顶部 import 增加两行：

```python
import time
from app.core.config import settings
from app.services import intent_client
```

**3b.** 新增节点（放在 `cancel_booking` 定义之前）——模型判 unclear 时的"保留草稿并追问"路径：

```python
def clarify_unclear(state: AgentState) -> dict:
    """unclear：不触碰 booking/candidates，只追加一句追问并保持确认等待。"""
    return {"messages": [AIMessage(content="好的，草稿先保留。您想怎么调整，或者确认后告诉我提交时机。")],
            "awaiting_confirm": True}
```

**3c.** 节点注册与接线（graph 装配段）：`builder.add_node("clarify_unclear", clarify_unclear)`；`builder.add_edge("clarify_unclear", END)`；classify 的条件边映射追加 `"clarify": "clarify_unclear"`。

**3d.** `route_intent`（L167）整体替换为：

```python
def route_intent(state: AgentState) -> str:
    if state.get("intent") == "qa":
        return "answer_qa"
    if state.get("awaiting_confirm"):
        mode = settings.BOOKING_INTENT_MODE
        if mode in ("shadow", "local"):
            booking = state.get("booking") or {}
            payload = {"stage": "awaiting_confirm",
                       "date": booking.get("date"), "start_time": booking.get("start_time"),
                       "end_time": booking.get("end_time"), "people": booking.get("people"),
                       "candidates": [c.get("name") for c in (state.get("candidates") or []) if c.get("name")],
                       "latest": _last_text(state)}
        if mode == "local":
            intent = intent_client.classify(payload)["intent"]      # 客户端内部已降级 unclear
        elif mode == "shadow":
            intent = judge_intent(state)                            # 旧分支是唯一执行者
            model_intent = intent_client.classify(payload)["intent"]
            logger.info("shadow %s", json.dumps(
                {"ts": time.time(), "latest": _last_text(state)[:80],
                 "legacy": intent, "model": model_intent}, ensure_ascii=False))
        else:
            intent = judge_intent(state)                            # legacy 原样
        if intent == "confirm":
            return "create_reservation"
        if intent in ("cancel", "cancel_draft"):
            return "cancel_booking"
        if intent == "ask":
            return "answer_qa"          # 问答只追加消息 → 草稿保留，下一轮自动回到确认轮
        if intent == "unclear":
            return "clarify"            # 保留草稿并追问（新节点）
        return "revise"                 # modify → 放下确认闸门走提取再推荐
    return "extract_info"
```

## 启动模型服务（ml/ 目录）

```powershell
.\.venv\Scripts\python.exe -m uvicorn model_server:app --host 127.0.0.1 --port 8101 --workers 1
```

## 回退演练（§7.7）

1. `shadow` 模式跑若干轮对话 → 检查日志里 legacy vs model 的一致率；
2. 切 `local` 后**关停 uvicorn** → 预期：每个意图请求都降级 unclear → 澄清话术，**零提交**；
3. 切回 `legacy` 并重载服务 → 功能恢复，授权保护不变。

## 第一版明确不做

- §7.6 确认门槛（界面摘要按钮 + 幂等键）单列下一版；
- slots 适配器不接（先证 intent 收益）；
- 影子分支不调用任何写工具（结构上也不可能：shadow 只 log）。
