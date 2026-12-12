#!/usr/bin/env python3
"""Append text, last Chibi reply, or clipboard contents to today's Obsidian daily note."""
import datetime
import os
import pathlib
import subprocess

VAULT = pathlib.Path.home() / "Documents" / "Obsidian Vault"
IGNORED_REPLIES = {"Running plugin…", "Thinking…", "Searching…", "Done"}


def get_clipboard() -> str:
    try:
        res = subprocess.run(
            ["wl-paste", "--no-newline"], capture_output=True, text=True, timeout=2
        )
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""


def main() -> int:
    text = os.environ.get("CHIBI_TEXT", "").strip()
    reply = os.environ.get("CHIBI_REPLY", "").strip()
    source = "input"
    content = text
    if not content and reply and reply not in IGNORED_REPLIES:
        content = reply
        source = "reply"
    if not content:
        content = get_clipboard()
        source = "clipboard"
    if not content:
        print("Nothing to save: type text, have a reply, or copy text to clipboard.")
        return 1

    VAULT.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now()
    note_path = VAULT / f"{now:%Y-%m-%d}.md"
    stamp = now.strftime("%H:%M")
    block = f"\n- **{stamp}** ({source})\n"
    for line in content.splitlines():
        block += f"  {line}\n"

    needs_header = not note_path.exists() or note_path.stat().st_size == 0
    with note_path.open("a", encoding="utf-8") as f:
        if needs_header:
            f.write(f"# {now:%Y-%m-%d}\n")
        f.write(block)

    preview = content.replace("\n", " ")[:90]
    print(f"Saved from **{source}** to [{note_path.name}](file://{note_path}):\n\n> {preview}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
