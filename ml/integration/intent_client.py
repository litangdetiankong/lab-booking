"""intent_client.py —— 本地意图模型客户端（文档 §7.3）

最终落位：lab-booking/server/app/services/intent_client.py
职责：只发送允许的上下文字段（stage/date/time/people/candidates/latest）；
2 秒超时；响应非五类、空值、连接失败一律降级为 unclear——不因失败而提交。
"""
import httpx

from app.core.config import settings

_LABELS = {"confirm", "modify", "cancel_draft", "ask", "unclear"}


def classify(payload: dict) -> dict:
    """payload 由 graph.route_intent 组装（只含允许字段）。任何失败都降级 unclear。"""
    try:
        resp = httpx.post(settings.BOOKING_INTENT_URL + "/intent",
                          json=payload, timeout=settings.BOOKING_INTENT_TIMEOUT)
        data = resp.json()
        intent = (data or {}).get("intent")
        if intent not in _LABELS:
            return {"intent": "unclear", "model_version": (data or {}).get("model_version"),
                    "degraded": "bad-label"}
        return {"intent": intent, "model_version": (data or {}).get("model_version")}
    except Exception:
        return {"intent": "unclear", "model_version": None, "degraded": "unreachable"}
