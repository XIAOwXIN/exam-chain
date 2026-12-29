# -*- coding: utf-8 -*-
"""
llm_proxy.py —— OpenAI 兼容的透明代理（超轻量，挂在 app.py 上）

用途：让任何 OpenAI 兼容客户端（ChatBox、NextChat、Cursor、LangChain、
      openai-python SDK、curl……）都能通过你的服务器用 DeepSeek，
      而不需要把 DeepSeek key 发给每个用户。

接口（与 OpenAI 官方一致）：
  POST /v1/chat/completions     对话（支持 stream=true 流式）
  GET  /v1/models               模型列表

与 /solve 的区别：
  /solve    考试专用，题干 → 答案字母，由模型直接推理
  /v1/...   通用对话，原样转发给 DeepSeek，不干预内容

安全：
  - 复用 EXAM_TOKEN 鉴权
  - 复用 guard() 的限流与封禁
  - 有每日配额上限（PROXY_DAILY_LIMIT），防止一个用户的 key 被刷爆
"""

from __future__ import annotations

import os
import json
import time
import logging
from typing import Optional

import requests
from fastapi import Request, Header, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse

LOG = logging.getLogger("proxy")

LLM_BASE = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "60"))

# 每日对话次数上限（单 IP），0 = 不限
PROXY_DAILY_LIMIT = int(os.getenv("PROXY_DAILY_LIMIT", "0"))

_usage = {}          # ip -> [日期, 次数]
_usage_lock = __import__("threading").Lock()


def _check_daily_quota(ip: str) -> None:
    if PROXY_DAILY_LIMIT <= 0:
        return
    today = time.strftime("%Y-%m-%d")
    with _usage_lock:
        rec = _usage.get(ip)
        if rec is None or rec[0] != today:
            _usage[ip] = [today, 1]
            return
        rec[1] += 1
        if rec[1] > PROXY_DAILY_LIMIT:
            raise HTTPException(
                status_code=429,
                detail=f"daily quota exceeded ({PROXY_DAILY_LIMIT}/day)",
            )


def _forward(payload: dict, stream: bool, timeout: float):
    """转发到上游，返回 requests.Response"""
    if not LLM_API_KEY:
        raise HTTPException(status_code=503, detail="LLM_API_KEY not set on server")

    headers = {
        "Authorization": f"Bearer {LLM_API_KEY}",
        "Content-Type": "application/json",
    }
    body = dict(payload)
    body["stream"] = bool(stream)

    return requests.post(
        f"{LLM_BASE}/chat/completions",
        headers=headers,
        json=body,
        timeout=timeout,
        stream=stream,
    )


def register(app, require_auth, client_ip):
    """把 /v1/* 路由挂到 app 上。

    参数是 app.py 里的函数，避免循环 import。
    """

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request,
                               authorization: Optional[str] = Header(default=None)):
        # 注意：这是 async def。原因：
        #   request.body() 是协程，必须 await；在同步 def 里拿到的是 coroutine 对象。
        #   这里不用 async 也行的唯一办法是自己读 stream，太麻烦。
        # 阻塞的转发调用放在 run_in_threadpool 里，避免卡住事件循环。
        ip = require_auth(request, authorization)
        _check_daily_quota(ip)

        try:
            payload = json.loads(await request.body() or b"{}")
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="invalid json")

        if not payload.get("messages"):
            raise HTTPException(status_code=400, detail="messages required")

        stream = bool(payload.get("stream"))
        # 去掉客户端可能带的 model 覆盖，统一用服务器配置的
        payload.pop("model", None)
        payload["model"] = os.getenv("LLM_MODEL", "deepseek-chat")

        t0 = time.time()

        # ---- 流式 ----
        if stream:
            from starlette.concurrency import run_in_threadpool
            try:
                up = await run_in_threadpool(_forward, payload, True, LLM_TIMEOUT)
            except requests.RequestException as e:
                raise HTTPException(status_code=502, detail=f"upstream: {e}")

            if up.status_code != 200:
                raise HTTPException(status_code=up.status_code,
                                    detail=up.text[:300])

            def gen():
                try:
                    for chunk in up.iter_lines(chunk_size=None):
                        if chunk:
                            yield chunk + b"\n\n"
                finally:
                    up.close()
                    LOG.info("流式对话结束 %s（%.1fs）", ip, time.time() - t0)

            return StreamingResponse(
                gen(),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )

        # ---- 非流式 ----
        from starlette.concurrency import run_in_threadpool
        try:
            up = await run_in_threadpool(_forward, payload, False, LLM_TIMEOUT)
            data = up.json()
        except requests.Timeout:
            raise HTTPException(status_code=504, detail="upstream timeout")
        except requests.RequestException as e:
            raise HTTPException(status_code=502, detail=f"upstream: {e}")

        if up.status_code != 200:
            LOG.warning("上游 %d：%s", up.status_code, str(data)[:200])
            return JSONResponse(status_code=up.status_code, content=data)

        usage = data.get("usage") or {}
        LOG.info("对话 %s  prompt=%s completion=%s  %.1fs",
                 ip, usage.get("prompt_tokens"), usage.get("completion_tokens"),
                 time.time() - t0)
        return JSONResponse(content=data)

    @app.get("/v1/models")
    def list_models(request: Request,
                    authorization: Optional[str] = Header(default=None)):
        require_auth(request, authorization)
        model = os.getenv("LLM_MODEL", "deepseek-chat")
        return {
            "object": "list",
            "data": [
                {"id": model, "object": "model", "created": 0, "owned_by": "deepseek"},
            ],
        }

    return app
