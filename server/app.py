# -*- coding: utf-8 -*-
"""
app.py —— 云端解题服务（FastAPI，无题库，全部交给大模型）

接口：
  GET  /health                  健康检查
  POST /solve                   解题（大模型推理）
  GET  /stats                   请求统计
  GET  /whoami                  返回请求方 IP / 白名单状态
  POST /v1/chat/completions     OpenAI 兼容对话代理（llm_proxy.py）
  GET  /v1/models               模型列表

启动：
  python -m uvicorn app:app --host 0.0.0.0 --port 8000
或：
  docker compose up -d
"""

from __future__ import annotations

import os
import time
import sqlite3
import hashlib
import logging
import threading
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

BASE = Path(__file__).resolve().parent
LOG = logging.getLogger("server")


def _load_dotenv(path: Path) -> None:
    """Load a simple KEY=VALUE .env file before importing solver/proxy.

    Existing process environment variables take precedence.
    """
    if not path.is_file():
        return
    try:
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            if key:
                os.environ.setdefault(key, value)
    except OSError as exc:
        LOG.warning("读取 .env 失败：%s", exc)


_load_dotenv(BASE / ".env")

import solver

TOKEN = os.getenv("EXAM_TOKEN", "CHANGE_ME_TOKEN")
DB_PATH = Path(os.getenv("DB_PATH", BASE / "requests.db"))

logging.basicConfig(
    level=getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO),
    format="%(asctime)s %(levelname)-7s %(name)-9s %(message)s",
)

app = FastAPI(title="exam-chain solver", version="2.0")

# ----------------------------------------------------------------------------
# 数据模型
# ----------------------------------------------------------------------------
class SolveReq(BaseModel):
    kind: str = Field(default="choice")
    stem: str = ""
    options: dict = Field(default_factory=dict)
    key: Optional[str] = None
    blocks: Optional[list] = None


# ----------------------------------------------------------------------------
# 初始化
# ----------------------------------------------------------------------------
def init_db() -> None:
    con = sqlite3.connect(DB_PATH)
    con.execute("""
        CREATE TABLE IF NOT EXISTS req_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            kind TEXT,
            stem_hash TEXT,
            stem_head TEXT,
            answer TEXT,
            source TEXT,
            confidence REAL,
            elapsed_ms INTEGER,
            client TEXT
        )
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_hash ON req_log(stem_hash)")
    con.commit()
    con.close()


def log_request(req: SolveReq, result: dict, client: str) -> None:
    try:
        con = sqlite3.connect(DB_PATH, timeout=3)
        con.execute(
            "INSERT INTO req_log (ts,kind,stem_hash,stem_head,answer,source,confidence,elapsed_ms,client)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (
                time.time(), req.kind,
                hashlib.sha256(req.stem.encode("utf-8")).hexdigest()[:16],
                req.stem[:60],
                result.get("answer") or "",
                result.get("source") or "",
                float(result.get("confidence") or 0),
                int(result.get("elapsed_ms") or 0),
                client,
            ),
        )
        con.commit()
        con.close()
    except sqlite3.Error as e:
        LOG.warning("写入请求日志失败：%s", e)


@app.on_event("startup")
def _startup() -> None:
    init_db()
    LOG.info("模型：%s @ %s", solver.LLM_MODEL, solver.LLM_BASE)


# 建表也放在导入时做一次：TestClient / --reload / 直接 import 都能用
init_db()


# ----------------------------------------------------------------------------
# 鉴权
# ----------------------------------------------------------------------------
def check_auth(authorization: Optional[str]) -> None:
    if not TOKEN or TOKEN == "CHANGE_ME_TOKEN":
        raise HTTPException(
            status_code=503,
            detail="EXAM_TOKEN not configured; copy .env.example to .env and set a long random token",
        )
    expect = f"Bearer {TOKEN}"
    if authorization != expect:
        raise HTTPException(status_code=401, detail="bad token")


# ----------------------------------------------------------------------------
# 访问控制：IP 白名单（可选）+ 限流 + 失败封禁
# ----------------------------------------------------------------------------
ALLOW_IPS = {x.strip() for x in os.getenv("ALLOW_IPS", "").split(",") if x.strip()}
RATE_LIMIT = int(os.getenv("RATE_LIMIT", "120"))
FAIL_LIMIT = int(os.getenv("FAIL_LIMIT", "10"))
BAN_MINUTES = int(os.getenv("BAN_MINUTES", "30"))

_rate = {}      # ip -> [窗口起始秒, 计数]
_fails = {}     # ip -> [失败计数, 首次失败时刻]
_banned = {}    # ip -> 解封时刻
_guard_lock = threading.Lock()


def client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    xri = request.headers.get("x-real-ip")
    if xri:
        return xri.strip()
    return request.client.host if request.client else "?"


def guard(request: Request) -> str:
    ip = client_ip(request)
    now = time.time()

    with _guard_lock:
        if ALLOW_IPS and ip not in ALLOW_IPS:
            LOG.warning("IP 不在白名单，拒绝：%s", ip)
            raise HTTPException(status_code=403, detail="ip not allowed")

        until = _banned.get(ip)
        if until and now < until:
            left = int(until - now)
            LOG.warning("IP 封禁中，拒绝：%s（剩余 %ds）", ip, left)
            raise HTTPException(status_code=429, detail=f"banned, retry in {left}s")
        if until and now >= until:
            _banned.pop(ip, None)
            _fails.pop(ip, None)

        win = _rate.get(ip)
        if win is None or now - win[0] >= 60:
            _rate[ip] = [now, 1]
        else:
            win[1] += 1
            if win[1] > RATE_LIMIT:
                LOG.warning("IP 超限：%s（%d/min）", ip, win[1])
                raise HTTPException(status_code=429, detail="rate limit")

    return ip


def note_auth_fail(ip: str) -> None:
    now = time.time()
    with _guard_lock:
        rec = _fails.get(ip)
        if rec is None or now - rec[1] > 3600:
            _fails[ip] = [1, now]
            return
        rec[0] += 1
        if rec[0] >= FAIL_LIMIT:
            _banned[ip] = now + BAN_MINUTES * 60
            LOG.warning("IP %s 认证失败 %d 次，封禁 %d 分钟", ip, rec[0], BAN_MINUTES)


def note_auth_ok(ip: str) -> None:
    with _guard_lock:
        _fails.pop(ip, None)


def require_auth(request: Request, authorization: Optional[str]) -> str:
    ip = guard(request)
    try:
        check_auth(authorization)
    except HTTPException:
        note_auth_fail(ip)
        raise
    note_auth_ok(ip)
    return ip


# ----------------------------------------------------------------------------
# 路由
# ----------------------------------------------------------------------------
@app.get("/health")
def health():
    return {
        "ok": True,
        "model": solver.LLM_MODEL,
        "llm_ready": bool(solver.LLM_API_KEY),
        "ip_restricted": bool(ALLOW_IPS),
        "ts": int(time.time()),
    }


@app.get("/whoami")
def whoami(request: Request,
           authorization: Optional[str] = Header(default=None)):
    ip = client_ip(request)
    return {
        "your_ip": ip,
        "allowlist": sorted(ALLOW_IPS) if ALLOW_IPS else [],
        "allowed": (not ALLOW_IPS) or (ip in ALLOW_IPS),
        "rate_limit_per_min": RATE_LIMIT,
        "has_token": bool(authorization),
    }


@app.post("/solve")
def solve(req: SolveReq, request: Request,
          authorization: Optional[str] = Header(default=None)):
    # 同步 def：内部 requests.post 是阻塞 IO，FastAPI 会放进线程池，
    # 避免一个慢模型请求阻塞其他用户。
    client = require_auth(request, authorization)
    t0 = time.time()

    if req.blocks:
        parsed = solver.parse_blocks(req.blocks)
        if not parsed:
            raise HTTPException(status_code=400, detail="cannot parse blocks")
        kind = parsed["kind"]
        stem = parsed["stem"]
        options = parsed["options"]
    else:
        kind = req.kind
        stem = req.stem
        options = req.options or {}

    if not stem or len(stem.strip()) < 3:
        raise HTTPException(status_code=400, detail="stem too short")
    req.kind, req.stem, req.options = kind, stem, options

    if not solver.LLM_API_KEY:
        result = {
            "ok": False,
            "error": "LLM_API_KEY not set",
            "elapsed_ms": int((time.time() - t0) * 1000),
        }
        log_request(req, result, client)
        return JSONResponse(status_code=503, content=result)

    try:
        ans, conf, raw = solver.solve_question(kind, stem, options)
    except Exception as e:
        LOG.error("模型调用失败：%s", e)
        return JSONResponse(status_code=503,
                            content={"ok": False, "error": f"llm: {e}"})

    if not ans:
        return JSONResponse(status_code=503,
                            content={"ok": False, "error": "llm returned no answer",
                                     "raw": raw[:200]})

    result = {
        "ok": True,
        "answer": ans,
        "kind": kind,
        "confidence": round(conf, 4),
        "source": "llm",
        "elapsed_ms": int((time.time() - t0) * 1000),
    }
    log_request(req, result, client)
    return result


@app.get("/stats")
def stats(request: Request,
          authorization: Optional[str] = Header(default=None)):
    require_auth(request, authorization)
    con = sqlite3.connect(DB_PATH)
    rows = con.execute(
        "SELECT source, COUNT(*), AVG(elapsed_ms) FROM req_log GROUP BY source"
    ).fetchall()
    total = con.execute("SELECT COUNT(*) FROM req_log").fetchone()[0]
    con.close()

    return {
        "requests": {
            "total": total,
            "by_source": [
                {"source": s or "?", "count": c, "avg_ms": int(a or 0)}
                for s, c, a in rows
            ],
        },
    }


# ----------------------------------------------------------------------------
# OpenAI 兼容代理
# ----------------------------------------------------------------------------
try:
    import llm_proxy
    llm_proxy.register(app, require_auth, client_ip)
    LOG.info("OpenAI 兼容代理已挂载：/v1/chat/completions")
except Exception as e:      # noqa: BLE001
    LOG.warning("代理挂载失败（不影响 /solve）：%s", e)
