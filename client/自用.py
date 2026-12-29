# -*- coding: utf-8 -*-
import os
import re
import sys
import time

DS_KEY = os.getenv("DEEPSEEK_API_KEY", "自己的API-key")
DS_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1/chat/completions")
DS_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

WINDOW_TITLE = "答题"
WINDOW_CLASS = "ThunderRT6FormDC"
VERBOSE = True

CODE_HINT = ("答题说明", "<<答题", "SPACE**********", "程序填空", "程序改错",
             "C:\\Exam\\", "C:\\exam\\", "试题文件夹", "完成程序填空")
OPT_PREFIX = re.compile(r"^\s*[（(]?\s*([A-Z])\s*[)）\.、:：]\s*(.*)$")
CJK = re.compile(r"[\u4e00-\u9fff]")

_win = None


def find_hwnd(title, cls):
    try:
        import win32gui
    except ImportError:
        return None
    hit = []

    def cb(h, _):
        if win32gui.GetWindowText(h) == title and win32gui.GetClassName(h) == cls:
            hit.append(h)
        return True

    win32gui.EnumWindows(cb, None)
    return hit[0] if hit else None


def get_window():
    global _win
    if _win is not None:
        try:
            if _win.exists():
                return _win
        except Exception:
            pass
    from pywinauto import Application
    h = find_hwnd(WINDOW_TITLE, WINDOW_CLASS)
    if not h:
        raise RuntimeError("没找到窗口 " + WINDOW_TITLE)
    app = Application(backend="win32").connect(handle=h)
    _win = app.window(handle=h)
    return _win


def read_blocks(win):
    out = []
    for d in win.descendants():
        try:
            t = d.window_text()
        except Exception:
            continue
        if not t or not t.strip():
            continue
        try:
            c = d.class_name() or ""
        except Exception:
            c = ""
        out.append((t.strip(), c))
    return out


def parse(blocks):
    if not blocks:
        return None
    texts = [t for t, _ in blocks]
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


def _chat(messages, temperature=0, max_tokens=16, timeout=90):
    try:
        import requests
    except ImportError:
        return None, "缺少 requests 库"
    if not DS_KEY:
        return None, "未配置 DEEPSEEK_API_KEY"
    headers = {
        "Authorization": "Bearer " + DS_KEY,
        "Content-Type": "application/json",
    }
    body = {
        "model": DS_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    last = ""
    for attempt in range(2):
        try:
            r = requests.post(DS_URL, headers=headers, json=body, timeout=timeout)
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"], ""
            last = "HTTP {}".format(r.status_code)
        except Exception as e:
            last = e.__class__.__name__
        if attempt == 0:
            time.sleep(1)
    return None, last


def parse_answer(raw, kind, options):
    if not raw:
        return ""
    t = raw.strip()
    if kind == "judge":
        if "正确" in t or t.upper() in ("T", "TRUE", "对", "√"):
            return "正确"
        if "错误" in t or t.upper() in ("F", "FALSE", "错", "×"):
            return "错误"
        return ""
    allowed = set(options.keys()) if options else set("ABCDEFGH")
    m = re.search(r"(?<![A-Za-z])([A-H])(?![A-Za-z])", t.upper())
    if m and m.group(1) in allowed:
        return m.group(1)
    for ch in t.upper():
        if ch in allowed:
            return ch
    return ""


def ask_choice(kind, stem, options):
    if kind == "judge":
        system = "你是Python程序答题助手。只输出“正确”或“错误”，不要解释。"
        user = "判断下列陈述是否正确：\n\n" + stem
        max_tokens = 8
    else:
        opts = "\n".join("{} . {}".format(k, v) for k, v in sorted(options.items()))
        system = "你是Python程序答题助手。只输出选项字母（A/B/C/D等），不要解释。"
        user = "请选择正确答案。\n\n题干：{}\n\n选项：\n{}".format(stem, opts)
        max_tokens = 8
    raw, err = _chat(
        [{"role": "system", "content": system},
         {"role": "user", "content": user}],
        temperature=0, max_tokens=max_tokens, timeout=60,
    )
    if raw is None:
        return None, err or "请求失败"
    ans = parse_answer(raw, kind, options)
    if not ans:
        return None, "模型输出无法解析: " + raw[:60]
    return ans, "local-deepseek"


def ask_code(stem):
    prompt = ("这是万维考试Python实操题，请给答案。"
              "填空要指出每处【?】填什么；改错要指出每处 FOUND 改成什么；"
              "编程题给完整代码。\n\n" + stem)
    raw, err = _chat(
        [{"role": "system", "content": "你是Python考试作答助手。直接给答案，简洁明确。"},
         {"role": "user", "content": prompt}],
        temperature=0, max_tokens=2048, timeout=150,
    )
    if raw is None:
        return None, err or "请求失败"
    return raw.strip(), "local-deepseek"


def solve_once():
    win = get_window()
    q = parse(read_blocks(win))
    if not q:
        print("没读到题目")
        return
    if VERBOSE:
        print("题型:", q["kind"])
        print("题干:", q["stem"][:200])
        if q["options"]:
            for k in sorted(q["options"]):
                print("  ({}) {}".format(k, q["options"][k][:60]))
        print("-" * 50)
    if q["kind"] == "code":
        print("问 AI 中...")
        ans, src = ask_code(q["stem"])
        print("=" * 50)
        print(ans if ans else "AI 没返回")
        print("=" * 50)
    else:
        ans, src = ask_choice(q["kind"], q["stem"], q["options"])
        if ans:
            print(">>> 答案:", ans, "| 来源:", src)
        else:
            print(">>> 未拿到答案 | 原因:", src)


if __name__ == "__main__":
    n = 1
    if len(sys.argv) > 1:
        try:
            n = int(sys.argv[1])
        except ValueError:
            n = 1
    for i in range(n):
        if n > 1:
            print("\n===== 第 {} 次 =====".format(i + 1))
        try:
            solve_once()
        except Exception as e:
            print("出错:", type(e).__name__, e)
        if i < n - 1:
            time.sleep(1.5)
