# -*- coding: utf-8 -*-
"""
solver.py —— 大模型调用与答案格式解析（无本地题库，全部交给模型）

模型调用走 OpenAI 兼容 /chat/completions，低温度、限制输出长度，并把输出归一化
为单个选项字母或 正确/错误。
"""

from __future__ import annotations

import os
import re
import time
import logging

import requests

LOG = logging.getLogger("solver")

LLM_BASE = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "20"))

CHOICE_PROMPT = """你是 Python 程序设计课程的答题助手。只输出答案字母，不要解释、不要标点、不要换行。

规则：
1. 仔细读题干和四个选项，特别注意代码题的输出结果；
2. 只输出一个大写字母（A/B/C/D/E...）；
3. 如果无法确定，输出最可能的一个字母，仍不要解释。

题干：{stem}

选项：
{options}
"""

JUDGE_PROMPT = """你是 Python 程序设计课程的答题助手。只输出"正确"或"错误"两个词之一，不要解释。

题干：{stem}
"""

CODE_HINT = ("答题说明", "<<答题", "SPACE**********", "程序填空", "程序改错",
             "C:\\Exam\\", "C:\\exam\\", "试题文件夹", "完成程序填空")
OPT_PREFIX = re.compile(r"^\s*[（(]?\s*([A-Z])\s*[)）\.、:：]\s*(.*)$")
CJK = re.compile(r"[\u4e00-\u9fff]")


def parse_blocks(blocks) -> dict | None:
    """在服务端解析客户端上传的原始控件文本块，本地客户端无需暴露解析逻辑。"""
    if not blocks:
        return None
    texts = []
    for b in blocks:
        if isinstance(b, dict):
            t = str(b.get("text", "")).strip()
        elif isinstance(b, (list, tuple)) and b:
            t = str(b[0]).strip()
        else:
            t = str(b).strip()
        if t:
            texts.append(t)
    if not texts:
        return None

    code = next((t for t in texts if any(h in t for h in CODE_HINT)), None)
    if code:
        return {"kind": "code", "stem": code, "options": {}}

    cand = [t for t in texts if re.search(r"[（(][A-Z][)）]", t)]
    if cand:
        q = max(cand, key=len)
        q = q.replace("\r\n", "\n").replace("\r", "\n")
        opts, head = {}, []
        for ln in (x.strip() for x in q.split("\n") if x.strip()):
            m = OPT_PREFIX.match(ln)
            if m:
                opts[m.group(1)] = m.group(2).strip()
            else:
                head.append(ln)
        return {"kind": "choice", "stem": " ".join(head), "options": opts}

    c2 = [t for t in texts if CJK.search(t) and len(t) >= 6]
    if c2:
        return {"kind": "judge", "stem": max(c2, key=len), "options": {}}
    return None


def ask_code(stem: str) -> tuple:
    """实操题（填空/改错/编程）：返回完整答案文本。"""
    if not LLM_API_KEY:
        return "", 0.0, "no api key"
    prompt = (
        "这是万维考试Python实操题，请给答案。"
        "填空要指出每处【?】填什么；改错要指出每处 FOUND 改成什么；"
        "编程题给完整代码。\n\n" + stem
    )
    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": "你是Python考试作答助手。直接给答案，简洁明确。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
        "max_tokens": 1800,
        "stream": False,
    }
    headers = {
        "Authorization": f"Bearer {LLM_API_KEY}",
        "Content-Type": "application/json",
    }
    last_err = ""
    for attempt in range(1, 4):
        try:
            r = requests.post(f"{LLM_BASE}/chat/completions", headers=headers,
                              json=payload, timeout=max(LLM_TIMEOUT, 120))
            if r.status_code != 200:
                last_err = f"HTTP {r.status_code}: {r.text[:150]}"
            else:
                raw = (r.json()["choices"][0]["message"]["content"] or "").strip()
                if raw:
                    return raw, 0.90, raw
                last_err = "empty output"
        except requests.RequestException as e:
            last_err = f"{e.__class__.__name__}: {e}"
        if attempt < 3:
            time.sleep(0.6 * attempt)
    LOG.warning("实操题模型三次尝试均失败：%s", last_err)
    return "", 0.0, last_err


def solve_question(kind: str, stem: str, options: dict) -> tuple:
    if kind == "code":
        return ask_code(stem)
    return ask_llm(kind, stem, options)


def _format_options(options: dict) -> str:
    if not options:
        return "（无选项）"
    return "\n".join(f"{k}. {v}" for k, v in sorted(options.items()))


def ask_llm(kind: str, stem: str, options: dict) -> tuple:
    """调用模型，返回 (answer, confidence, raw_text)。answer 为空表示失败。"""
    if not LLM_API_KEY:
        return "", 0.0, "no api key"

    if kind == "judge":
        prompt = JUDGE_PROMPT.format(stem=stem)
        allowed = ("正确", "错误")
    else:
        prompt = CHOICE_PROMPT.format(stem=stem, options=_format_options(options))
        allowed = tuple(options.keys()) or tuple("ABCDEFGH")

    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": "你只输出最终答案本身，不加任何解释。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.0,
        "max_tokens": 8,
        "stream": False,
    }
    headers = {
        "Authorization": f"Bearer {LLM_API_KEY}",
        "Content-Type": "application/json",
    }

    last_err = ""
    for attempt in range(1, 4):
        try:
            t0 = time.time()
            r = requests.post(
                f"{LLM_BASE}/chat/completions",
                headers=headers,
                json=payload,
                timeout=LLM_TIMEOUT,
            )
            if r.status_code != 200:
                last_err = f"HTTP {r.status_code}: {r.text[:150]}"
            else:
                raw = (r.json()["choices"][0]["message"]["content"] or "").strip()
                ans = parse_answer(raw, allowed)
                if ans:
                    LOG.info("模型给出 %s（%d ms）", ans, int((time.time() - t0) * 1000))
                    return ans, 0.90, raw
                last_err = f"无法解析输出：{raw[:80]!r}"
        except requests.RequestException as e:
            last_err = f"{e.__class__.__name__}: {e}"
        if attempt < 3:
            time.sleep(0.6 * attempt)

    LOG.warning("模型三次尝试均失败：%s", last_err)
    return "", 0.0, last_err


def parse_answer(raw: str, allowed) -> str:
    """从模型输出里抠出答案。容忍 'C'、'答案：C'、'(C)'、'C.' 等格式。"""
    if not raw:
        return ""
    t = raw.strip()
    if "正确" in t or t in ("T", "True", "true", "对", "√"):
        return "正确" if "正确" in allowed else ""
    if "错误" in t or t in ("F", "False", "false", "错", "×"):
        return "错误" if "错误" in allowed else ""

    m = re.search(r"\b([A-H])\b", t.upper())
    if m and m.group(1) in allowed:
        return m.group(1)
    for ch in t.upper():
        if ch in allowed:
            return ch
    return ""


if __name__ == "__main__":
    print(parse_answer("答案：C", ("A", "B", "C", "D")))
    print(parse_answer("错误。", ("正确", "错误")))
