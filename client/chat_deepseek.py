# -*- coding: utf-8 -*-
import os
import sys
import requests

API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1/chat/completions")
MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
H = {"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"}

_history = [{"role": "system", "content": "你是助手"}]


def _show(text):
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "gbk"
        print(text.encode(enc, "replace").decode(enc))


def ask(t, m=None):
    if not API_KEY:
        raise RuntimeError("请先设置环境变量 DEEPSEEK_API_KEY")
    if m is None:
        m = _history
    m.append({"role": "user", "content": t})
    try:
        resp = requests.post(URL, headers=H, json={
            "model": MODEL,
            "messages": m,
            "temperature": 0.7,
        }, timeout=120)
        resp.raise_for_status()
        a = resp.json()["choices"][0]["message"]["content"]
    except Exception:
        m.pop()
        raise
    m.append({"role": "assistant", "content": a})
    _show(a)
    return a


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(ask(" ".join(sys.argv[1:])))
        raise SystemExit(0)
    while True:
        try:
            q = input("\n你：")
        except (EOFError, KeyboardInterrupt):
            print("\n退出")
            break
        if q.strip().lower() == "exit":
            break
        if not q.strip():
            continue
        try:
            ask(q)
        except Exception as e:
            print("出错:", e)
