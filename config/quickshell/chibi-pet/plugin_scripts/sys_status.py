#!/usr/bin/env python3
"""Compact live system & active audio snapshot for Chibi-Pet."""
import pathlib
import subprocess


def read_mem() -> str:
    info = {}
    for line in pathlib.Path("/proc/meminfo").read_text().splitlines():
        k, _, rest = line.partition(":")
        val = rest.strip().split()[0]
        if val.isdigit():
            info[k] = int(val)
    total = info.get("MemTotal", 0) / 1024 / 1024
    avail = info.get("MemAvailable", 0) / 1024 / 1024
    used = max(0.0, total - avail)
    pct = (used / total * 100) if total else 0
    return f"{used:.1f} / {total:.1f} GiB ({pct:.0f}%)"


def read_top_procs() -> list[str]:
    res = subprocess.run(
        ["ps", "-eo", "pcpu,pmem,comm", "--sort=-pcpu"],
        capture_output=True, text=True, timeout=3,
    )
    lines = [l.strip() for l in res.stdout.splitlines()[1:6] if l.strip()]
    out = []
    for l in lines[:4]:
        parts = l.split(None, 2)
        if len(parts) == 3:
            out.append(f"- `{parts[2]}`: {parts[0]}% cpu · {parts[1]}% ram")
    return out


def read_battery() -> str:
    for p in sorted(pathlib.Path("/sys/class/power_supply").glob("BAT*")):
        cap = (p / "capacity").read_text().strip() if (p / "capacity").exists() else "?"
        st = (p / "status").read_text().strip() if (p / "status").exists() else ""
        return f"{cap}% ({st.lower()})"
    return "AC"


def main() -> int:
    load1 = pathlib.Path("/proc/loadavg").read_text().split()[0]
    lines = [
        f"### System",
        f"- **RAM**: {read_mem()}",
        f"- **Load**: {load1} · **Battery**: {read_battery()}",
        "",
        "### Top processes",
        *read_top_procs(),
    ]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
