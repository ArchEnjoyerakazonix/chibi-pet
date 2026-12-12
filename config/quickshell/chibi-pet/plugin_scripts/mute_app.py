#!/usr/bin/env python3
"""Toggle PipeWire mute on the active Hyprland window app (or active game audio stream)."""
import json
import subprocess


def run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
    return res.stdout if res.returncode == 0 else ""


def active_window_info() -> tuple[str, int | None]:
    raw = run(["hyprctl", "activewindow", "-j"])
    if not raw:
        return "", None
    try:
        data = json.loads(raw)
        return str(data.get("class") or data.get("initialClass") or "").lower(), data.get("pid")
    except ValueError:
        return "", None


def parse_sink_inputs() -> list[dict]:
    raw = run(["pactl", "list", "sink-inputs"])
    streams: list[dict] = []
    cur: dict | None = None
    for line in raw.splitlines():
        s = line.strip()
        if s.startswith("Sink Input #"):
            if cur:
                streams.append(cur)
            cur = {"id": s.split("#", 1)[1].strip(), "muted": False, "app": "", "pid": None}
        elif cur:
            if s.startswith("Mute:"):
                cur["muted"] = s.split(":", 1)[1].strip().lower() == "yes"
            elif s.startswith("application.name ="):
                cur["app"] = s.split("=", 1)[1].strip().strip('"')
            elif s.startswith("application.process.id ="):
                try:
                    cur["pid"] = int(s.split("=", 1)[1].strip().strip('"'))
                except ValueError:
                    pass
    if cur:
        streams.append(cur)
    return streams


def main() -> int:
    streams = parse_sink_inputs()
    if not streams:
        print("No active audio streams found.")
        return 0

    win_class, win_pid = active_window_info()
    target = None
    if win_pid:
        target = next((st for st in streams if st["pid"] == win_pid), None)
    if not target and win_class:
        target = next((st for st in streams if win_class in st["app"].lower()), None)
    if not target:
        # Fallback: pick running game/wine .exe or non-ambient/non-mpv stream.
        target = next(
            (st for st in streams if st["app"].lower().endswith(".exe")),
            next(
                (st for st in streams if st["app"] not in ("Ambient Focus", "mpv", "quasar-companion")),
                streams[0],
            ),
        )

    subprocess.run(["pactl", "set-sink-input-mute", target["id"], "toggle"], check=True)
    new_state = "Muted" if not target["muted"] else "Unmuted"
    print(f"**{new_state}** `{target['app'] or ('stream #' + target['id'])}` (sink-input `{target['id']}`)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
