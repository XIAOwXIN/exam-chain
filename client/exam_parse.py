# -*- coding: utf-8 -*-
import json
import os
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

WINDOW_TITLE = "答题"
WINDOW_CLASS = "ThunderRT6FormDC"


def load_config():
    cfg = {}
    cfg_path = Path(os.getenv("APPDATA", "")) / "exam_chain" / "client.json"
    try:
        if cfg_path.is_file():
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        cfg = {}
    url = os.getenv("EXAM_GATEWAY_URL") or cfg.get("url") or ""
    token = os.getenv("EXAM_GATEWAY_TOKEN") or cfg.get("token") or ""
    return url.rstrip("/"), token


def window_blocks():
    try:
        import win32gui
    except ImportError:
        raise RuntimeError("没有安装：pywin32")

    found = []

    def enum_window(hwnd, _):
        try:
            if win32gui.GetWindowText(hwnd) == WINDOW_TITLE and win32gui.GetClassName(hwnd) == WINDOW_CLASS:
                found.append(hwnd)
        except Exception:
            pass
        return True

    win32gui.EnumWindows(enum_window, None)
    if not found:
        return []

    blocks = []
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from pywinauto import Application
    except ImportError:
        raise RuntimeError("没有安装：pywinauto")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            app = Application(backend="win32").connect(handle=found[0])
            for d in app.window(handle=found[0]).descendants():
                try:
                    text = d.window_text().strip()
                    if text:
                        blocks.append({"text": text, "class": d.class_name() or ""})
                except Exception:
                    continue
    except Exception:
        return blocks
    return blocks


def fetch_answer(base, token, blocks):
    try:
        import requests
    except ImportError:
        return "没有安装：requests"
    try:
        resp = requests.post(
            base + "/solve",
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
            json={"blocks": blocks},
            timeout=180,
        )
    except Exception as exc:
        return "网络错误：" + exc.__class__.__name__
    if resp.status_code != 200:
        return "请求失败：HTTP " + str(resp.status_code)
    try:
        return str(resp.json().get("answer") or "未拿到答案")
    except Exception:
        return "返回格式异常"


def solve():
    for module, name in (("requests", "requests"), ("win32gui", "pywin32"), ("pywinauto", "pywinauto")):
        try:
            __import__(module)
        except ImportError:
            print("没有安装：" + name)
            return

    base, token = load_config()
    if not base or not token:
        print("缺少配置")
        return
    try:
        blocks = window_blocks()
    except RuntimeError as exc:
        print(str(exc))
        return
    except Exception:
        blocks = []
    if not blocks:
        print("没读到题目")
        return
    print(fetch_answer(base, token, blocks))


if __name__ == "__main__":
    solve()
