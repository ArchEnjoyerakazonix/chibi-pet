#!/usr/bin/env python3
"""Token-optimized Wayland/Hyprland desktop automation MCP server for chibi-pet."""
import csv
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from mcp.server.fastmcp import FastMCP, Image
from PIL import Image as PILImage, ImageDraw

mcp = FastMCP("desktop-control")

KEYCODES = {
    "esc": 1, "escape": 1,
    "1": 2, "2": 3, "3": 4, "4": 5, "5": 6, "6": 7, "7": 8, "8": 9, "9": 10, "0": 11,
    "minus": 12, "-": 12, "equal": 13, "=": 13,
    "backspace": 14, "tab": 15,
    "q": 16, "w": 17, "e": 18, "r": 19, "t": 20, "y": 21, "u": 22, "i": 23, "o": 24, "p": 25,
    "enter": 28, "return": 28,
    "ctrl": 29, "control": 29, "lctrl": 29, "leftctrl": 29,
    "a": 30, "s": 31, "d": 32, "f": 33, "g": 34, "h": 35, "j": 36, "k": 37, "l": 38,
    "shift": 42, "lshift": 42, "leftshift": 42,
    "z": 44, "x": 45, "c": 46, "v": 47, "b": 48, "n": 49, "m": 50,
    "comma": 51, ",": 51, "dot": 52, "period": 52, ".": 52, "slash": 53, "/": 53,
    "alt": 56, "lalt": 56, "leftalt": 56,
    "space": 57, "capslock": 58,
    "f1": 59, "f2": 60, "f3": 61, "f4": 62, "f5": 63, "f6": 64,
    "f7": 65, "f8": 66, "f9": 67, "f10": 68, "f11": 87, "f12": 88,
    "home": 102, "up": 103, "pageup": 104, "pgup": 104,
    "left": 105, "right": 106, "end": 107, "down": 108,
    "pagedown": 109, "pgdn": 109, "insert": 110, "delete": 111, "del": 111,
    "super": 125, "meta": 125, "win": 125, "leftmeta": 125,
}

BUTTON_CLICK = {"left": "0xC0", "right": "0xC1", "middle": "0xC2"}
BUTTON_DOWN = {"left": "0x40", "right": "0x41", "middle": "0x42"}
BUTTON_UP = {"left": "0x80", "right": "0x81", "middle": "0x82"}


def _ydotool_env() -> dict[str, str]:
    env = os.environ.copy()
    if not env.get("YDOTOOL_SOCKET"):
        candidate = f"/run/user/{os.getuid()}/.ydotool_socket"
        if Path(candidate).exists():
            env["YDOTOOL_SOCKET"] = candidate
    return env


def _run(cmd: list[str], env: dict[str, str] | None = None, input_bytes: bytes | None = None, timeout: float = 10.0) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(cmd, env=env, input=input_bytes, capture_output=True, timeout=timeout, check=False)


def _compact(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _hypr_json(kind: str) -> list | dict:
    proc = _run(["hyprctl", kind, "-j"])
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode(errors="replace").strip() or f"hyprctl {kind} failed")
    return json.loads(proc.stdout.decode("utf-8"))


def parse_key_combo(combo: str) -> list[str]:
    parts = [p.strip().lower() for p in str(combo or "").split("+") if p.strip()]
    if not parts:
        raise ValueError("Empty key specification")
    codes: list[int] = []
    for p in parts:
        if p.isdigit() and p not in KEYCODES:
            codes.append(int(p))
        elif p in KEYCODES:
            codes.append(KEYCODES[p])
        else:
            raise ValueError(f"Unknown key: {p}")
    return [f"{c}:1" for c in codes] + [f"{c}:0" for c in reversed(codes)]


def match_window(clients: list[dict], query: str) -> dict | None:
    q = str(query or "").strip().lower()
    if not q:
        return None
    for c in clients:
        if str(c.get("address", "")).lower() == q:
            return c
    for c in clients:
        if q in str(c.get("class", "")).lower() or q in str(c.get("title", "")).lower():
            return c
    return None


def _capture_png(monitor: str = "", window_address: str = "") -> tuple[bytes, int, int, int, int]:
    if not shutil.which("grim"):
        raise RuntimeError("grim is not installed")
    cmd = ["grim"]
    ox, oy = 0, 0
    if window_address:
        win = match_window(_hypr_json("clients"), window_address)
        if not win:
            raise ValueError(f"Window not found: {window_address}")
        x, y = win.get("at", [0, 0])
        w, h = win.get("size", [0, 0])
        ox, oy = int(x), int(y)
        cmd.extend(["-g", f"{ox},{oy} {int(w)}x{int(h)}"])
    elif monitor:
        for m in _hypr_json("monitors"):
            if m.get("name") == monitor:
                ox, oy = int(m.get("x", 0)), int(m.get("y", 0))
                break
        cmd.extend(["-o", monitor])
    else:
        mons = _hypr_json("monitors")
        if mons:
            ox = min(int(m.get("x", 0)) for m in mons)
            oy = min(int(m.get("y", 0)) for m in mons)
    cmd.append("-")
    proc = _run(cmd, timeout=10.0)
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(proc.stderr.decode(errors="replace").strip() or "grim failed")
    with PILImage.open(io.BytesIO(proc.stdout)) as im:
        ow, oh = im.size
    return proc.stdout, ox, oy, ow, oh


def _draw_grid(im: PILImage.Image, ox: int, oy: int, sx: float, sy: float) -> None:
    draw = ImageDraw.Draw(im)
    iw, ih = im.size
    step = 160 if iw >= 960 else 120
    for px in range(step, iw, step):
        draw.line([(px, 0), (px, ih)], fill=(0, 220, 255), width=1)
        draw.text((px + 3, 4), str(int(round(ox + px * sx))), fill=(255, 230, 0))
    for py in range(step, ih, step):
        draw.line([(0, py), (iw, py)], fill=(0, 220, 255), width=1)
        draw.text((4, py + 3), str(int(round(oy + py * sy))), fill=(255, 230, 0))


def parse_tesseract_tsv(tsv_text: str, query: str, ox: int = 0, oy: int = 0, limit: int = 10) -> list[dict]:
    q = " ".join(str(query or "").lower().split())
    if not q:
        return []
    words: list[dict] = []
    reader = csv.DictReader(io.StringIO(tsv_text), delimiter="\t")
    for row in reader:
        txt = (row.get("text") or "").strip()
        if not txt:
            continue
        try:
            left = int(row["left"])
            top = int(row["top"])
            width = int(row["width"])
            height = int(row["height"])
            conf = int(float(row.get("conf") or -1))
        except (KeyError, ValueError):
            continue
        if width <= 0 or height <= 0:
            continue
        words.append({
            "text": txt,
            "low": txt.lower(),
            "line_key": (row.get("block_num"), row.get("par_num"), row.get("line_num")),
            "x1": ox + left,
            "y1": oy + top,
            "x2": ox + left + width,
            "y2": oy + top + height,
            "conf": conf,
        })

    hits: list[dict] = []
    q_parts = q.split()
    n = len(q_parts)
    if n == 1:
        for w in words:
            if q in w["low"]:
                hits.append({
                    "t": w["text"],
                    "cx": (w["x1"] + w["x2"]) // 2,
                    "cy": (w["y1"] + w["y2"]) // 2,
                    "box": [w["x1"], w["y1"], w["x2"], w["y2"]],
                    "conf": w["conf"],
                })
    else:
        for i in range(0, len(words) - n + 1):
            span = words[i:i + n]
            if len({s["line_key"] for s in span}) != 1:
                continue
            joined = " ".join(s["low"] for s in span)
            if q in joined:
                x1 = min(s["x1"] for s in span)
                y1 = min(s["y1"] for s in span)
                x2 = max(s["x2"] for s in span)
                y2 = max(s["y2"] for s in span)
                hits.append({
                    "t": " ".join(s["text"] for s in span),
                    "cx": (x1 + x2) // 2,
                    "cy": (y1 + y2) // 2,
                    "box": [x1, y1, x2, y2],
                    "conf": min(s["conf"] for s in span),
                })
    hits.sort(key=lambda h: (h["t"].lower() != q, -h["conf"]))
    return hits[:limit]


def _ocr_find(query: str, monitor: str = "", window_address: str = "", lang: str = "eng+rus") -> list[dict]:
    if not shutil.which("tesseract"):
        raise RuntimeError("tesseract is not installed")
    png_bytes, ox, oy, _, _ = _capture_png(monitor=monitor, window_address=window_address)
    proc = _run(
        ["tesseract", "stdin", "stdout", "-l", lang, "--psm", "11", "tsv"],
        input_bytes=png_bytes,
        timeout=15.0,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode(errors="replace").strip() or "tesseract failed")
    return parse_tesseract_tsv(proc.stdout.decode("utf-8", errors="replace"), query, ox=ox, oy=oy)


def _move_cursor(x: int, y: int) -> None:
    mv = _run(["hyprctl", "dispatch", "movecursor", str(int(x)), str(int(y))])
    if mv.returncode != 0:
        raise RuntimeError(mv.stderr.decode(errors="replace").strip() or "movecursor failed")


@mcp.tool()
def list_windows() -> str:
    """List Hyprland monitors and windows (compact JSON)."""
    mons = [
        {"n": m.get("name"), "x": m.get("x"), "y": m.get("y"), "w": m.get("width"), "h": m.get("height"), "s": m.get("scale"), "f": m.get("focused")}
        for m in _hypr_json("monitors")
    ]
    wins = [
        {
            "a": c.get("address"),
            "c": c.get("class"),
            "t": c.get("title"),
            "w": (c.get("workspace") or {}).get("name"),
            "at": c.get("at"),
            "sz": c.get("size"),
            "f": c.get("focusHistoryID") == 0,
        }
        for c in _hypr_json("clients")
    ]
    return _compact({"monitors": mons, "windows": wins})


@mcp.tool()
def screenshot(monitor: str = "", window_address: str = "", max_width: int = 1280, grid: bool = False, quality: int = 72) -> list:
    """Capture JPEG screenshot (downscaled by default to save tokens; optional coordinate grid)."""
    png_bytes, ox, oy, ow, oh = _capture_png(monitor=monitor, window_address=window_address)
    with PILImage.open(io.BytesIO(png_bytes)) as im:
        rgb = im.convert("RGB")
        if max_width and max_width > 0 and rgb.width > max_width:
            nh = max(1, int(round(rgb.height * (max_width / rgb.width))))
            rgb = rgb.resize((int(max_width), nh), PILImage.Resampling.LANCZOS)
        iw, ih = rgb.size
        sx, sy = round(ow / iw, 4), round(oh / ih, 4)
        if grid:
            _draw_grid(rgb, ox, oy, sx, sy)
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=max(35, min(95, int(quality))), optimize=True)
        out_bytes = buf.getvalue()

    active = _hypr_json("activewindow")
    meta = {
        "ox": ox, "oy": oy, "ow": ow, "oh": oh,
        "iw": iw, "ih": ih, "sx": sx, "sy": sy,
        "act": f"{active.get('class', '')}:{active.get('title', '')[:40]}" if isinstance(active, dict) and active.get("address") else None,
    }
    return [_compact(meta), Image(data=out_bytes, format="jpeg")]


@mcp.tool()
def find_text(query: str, monitor: str = "", window_address: str = "", lang: str = "eng+rus") -> str:
    """Find text on screen via OCR and return exact center coordinates (no image tokens)."""
    hits = _ocr_find(query, monitor=monitor, window_address=window_address, lang=lang)
    return _compact({"query": query, "hits": hits})


@mcp.tool()
def click_text(query: str, window_address: str = "", button: str = "left", clicks: int = 1, lang: str = "eng+rus") -> str:
    """Find text via OCR and click its center in one step (saves image tokens and round-trips)."""
    hits = _ocr_find(query, window_address=window_address, lang=lang)
    if not hits:
        raise ValueError(f"Text not found on screen: {query}")
    top = hits[0]
    return click(top["cx"], top["cy"], button=button, clicks=clicks) + f" ('{top['t']}')"


@mcp.tool()
def focus_window(query: str) -> str:
    """Focus a window by address, class, or title."""
    win = match_window(_hypr_json("clients"), query)
    if not win:
        raise ValueError(f"Window not found: {query}")
    addr = win["address"]
    proc = _run(["hyprctl", "dispatch", "focuswindow", f"address:{addr}"])
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode(errors="replace").strip() or "focuswindow failed")
    return _compact({"focused": addr, "c": win.get("class"), "t": win.get("title")})


@mcp.tool()
def click(x: int, y: int, button: str = "left", clicks: int = 1) -> str:
    """Click at compositor coordinates (x, y)."""
    btn = BUTTON_CLICK.get(str(button or "left").lower())
    if not btn:
        raise ValueError("button must be left, right, or middle")
    clicks = max(1, min(5, int(clicks)))
    _move_cursor(x, y)
    time.sleep(0.04)
    cl = _run(["ydotool", "click", "-r", str(clicks), btn], env=_ydotool_env())
    if cl.returncode != 0:
        raise RuntimeError(cl.stderr.decode(errors="replace").strip() or "ydotool click failed")
    return f"Clicked {button} x{clicks} at ({int(x)},{int(y)})"


@mcp.tool()
def click_in_window(query: str, rel_x: int, rel_y: int, button: str = "left", clicks: int = 1) -> str:
    """Focus window matching query and click at coordinates relative to its top-left corner."""
    win = match_window(_hypr_json("clients"), query)
    if not win:
        raise ValueError(f"Window not found: {query}")
    _run(["hyprctl", "dispatch", "focuswindow", f"address:{win['address']}"])
    time.sleep(0.05)
    wx, wy = win.get("at", [0, 0])
    return click(int(wx) + int(rel_x), int(wy) + int(rel_y), button=button, clicks=clicks)


@mcp.tool()
def drag(x1: int, y1: int, x2: int, y2: int, button: str = "left") -> str:
    """Drag mouse from (x1, y1) to (x2, y2)."""
    key = str(button or "left").lower()
    if key not in BUTTON_DOWN:
        raise ValueError("button must be left, right, or middle")
    env = _ydotool_env()
    _move_cursor(x1, y1)
    time.sleep(0.04)
    down = _run(["ydotool", "click", BUTTON_DOWN[key]], env=env)
    if down.returncode != 0:
        raise RuntimeError(down.stderr.decode(errors="replace").strip() or "drag down failed")
    for step in range(1, 7):
        t = step / 6.0
        _move_cursor(int(round(x1 + (x2 - x1) * t)), int(round(y1 + (y2 - y1) * t)))
        time.sleep(0.02)
    up = _run(["ydotool", "click", BUTTON_UP[key]], env=env)
    if up.returncode != 0:
        raise RuntimeError(up.stderr.decode(errors="replace").strip() or "drag up failed")
    return f"Dragged {key} ({int(x1)},{int(y1)})->({int(x2)},{int(y2)})"


@mcp.tool()
def scroll(x: int, y: int, dx: int = 0, dy: int = -3) -> str:
    """Scroll wheel at (x, y) (negative dy = down)."""
    _move_cursor(x, y)
    time.sleep(0.03)
    sc = _run(["ydotool", "mousemove", "-w", "--", str(int(dx)), str(int(dy))], env=_ydotool_env())
    if sc.returncode != 0:
        raise RuntimeError(sc.stderr.decode(errors="replace").strip() or "ydotool scroll failed")
    return f"Scrolled ({int(dx)},{int(dy)}) at ({int(x)},{int(y)})"


@mcp.tool()
def type_text(text: str, press_enter: bool = False) -> str:
    """Type text via wtype/ydotool into focused window."""
    if text:
        proc = _run(["wtype", "--", text]) if shutil.which("wtype") else None
        if proc is None or proc.returncode != 0:
            fb = _run(["ydotool", "type", "--", text], env=_ydotool_env())
            if fb.returncode != 0:
                err = (proc.stderr if proc else b"").decode(errors="replace") + fb.stderr.decode(errors="replace")
                raise RuntimeError(err.strip() or "type_text failed")
    if press_enter:
        ent = _run(["ydotool", "key", "28:1", "28:0"], env=_ydotool_env())
        if ent.returncode != 0:
            raise RuntimeError(ent.stderr.decode(errors="replace").strip() or "ydotool enter failed")
    return f"Typed {len(text)} chars" + (" + Enter" if press_enter else "")


@mcp.tool()
def paste_text(text: str, press_enter: bool = False) -> str:
    """Paste Unicode/multiline text via clipboard (wl-copy + Ctrl+V)."""
    if not shutil.which("wl-copy"):
        return type_text(text, press_enter=press_enter)
    cp = _run(["wl-copy"], input_bytes=text.encode("utf-8"))
    if cp.returncode != 0:
        raise RuntimeError(cp.stderr.decode(errors="replace").strip() or "wl-copy failed")
    time.sleep(0.03)
    env = _ydotool_env()
    paste = _run(["ydotool", "key", "29:1", "47:1", "47:0", "29:0"], env=env)
    if paste.returncode != 0:
        raise RuntimeError(paste.stderr.decode(errors="replace").strip() or "ydotool Ctrl+V failed")
    if press_enter:
        time.sleep(0.03)
        ent = _run(["ydotool", "key", "28:1", "28:0"], env=env)
        if ent.returncode != 0:
            raise RuntimeError(ent.stderr.decode(errors="replace").strip() or "ydotool enter failed")
    return f"Pasted {len(text)} chars" + (" + Enter" if press_enter else "")


@mcp.tool()
def press_key(keys: str) -> str:
    """Press key or combo (e.g. 'enter', 'escape', 'ctrl+c', 'alt+tab')."""
    seq = parse_key_combo(keys)
    proc = _run(["ydotool", "key", *seq], env=_ydotool_env())
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode(errors="replace").strip() or "ydotool key failed")
    return f"Pressed {keys}"


@mcp.tool()
def hypr_dispatch(dispatcher: str, args: str = "") -> str:
    """Run Hyprland dispatcher (e.g. 'workspace', '2')."""
    cmd = ["hyprctl", "dispatch", dispatcher]
    if args:
        cmd.append(args)
    proc = _run(cmd)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode(errors="replace").strip() or "hyprctl dispatch failed")
    return proc.stdout.decode(errors="replace").strip() or "ok"


if __name__ == "__main__":
    mcp.run(transport="stdio")
