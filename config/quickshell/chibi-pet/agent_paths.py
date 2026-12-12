"""Find executables without relying on the desktop session's PATH."""
import os
from pathlib import Path
import shutil

from chat_store import ChatStore

STORE = ChatStore()
NAMES = {
    "antigravity": "agy",
    "hermes": "hermes-acp",
    "codex": "codex-acp",
    "claude": "claude-agent-acp",
    "codex_cli": "codex",
    "claude_cli": "claude",
}


def paths():
    saved = STORE.read("agent_paths", {})
    return saved if isinstance(saved, dict) else {}


def valid_file(value):
    path = Path(os.path.expandvars(os.path.expanduser(value)))
    return path.is_absolute() and path.is_file() and os.access(path, os.X_OK)


def locate(agent, configured=None):
    name = NAMES[agent]
    override = paths().get(agent, "") if configured is None else configured
    if override:
        expanded = os.path.abspath(os.path.expandvars(os.path.expanduser(override)))
        return (expanded, "custom") if valid_file(expanded) else (None, "Configured executable is missing or not executable")
    home = Path.home()
    candidates = []
    if agent == "hermes":
        candidates.extend([home / ".local/share/chibi-pet/hermes-agent/.venv/bin/hermes-acp",
                           home / ".hermes/hermes-agent/venv/bin/hermes-acp",
                           home / ".hermes/hermes-agent/.venv/bin/hermes-acp"])
    if agent in ("codex", "claude"):
        candidates.append(home / ".local/share/chibi-pet/adapters-next/node_modules/.bin" / name)
    found = shutil.which(name)
    if found:
        candidates.append(Path(found))
    candidates.extend([home / ".local/bin" / name, home / ".npm-global/bin" / name,
                       home / ".npm/bin" / name])
    for path in candidates:
        if valid_file(str(path)):
            return str(path), "auto"
    return None, f"{name} was not found. Install it or select its executable."


def set_path(agent, value):
    if agent not in NAMES or not isinstance(value, str):
        raise ValueError("Unknown agent or invalid path")
    value = value.strip()
    if value and not Path(os.path.expandvars(os.path.expanduser(value))).is_absolute():
        raise ValueError("Choose an absolute path to an executable file")
    if value and not valid_file(value):
        raise ValueError("Choose an absolute path to an executable file")
    if value and agent.endswith("_cli") and Path(value).name != NAMES[agent]:
        raise ValueError(f"The CLI executable must be named {NAMES[agent]}")
    saved = paths()
    if value:
        saved[agent] = os.path.abspath(os.path.expandvars(os.path.expanduser(value)))
    else:
        saved.pop(agent, None)
    if not STORE.write("agent_paths", saved):
        raise OSError("Could not save agent path")
    return saved.get(agent, "")
