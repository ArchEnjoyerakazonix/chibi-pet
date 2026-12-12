"""User plugin registry and n8n workflow integration for Chibi-Pet."""
import asyncio
import json
import os
import pathlib
import re
import shlex
import shutil
import tempfile
import tomllib
import urllib.error
import urllib.request

from chat_store import ChatStore
from plugin_actions import BUILTIN_ACTIONS, run_builtin
import action_catalog as catalog
import google_oauth

STORE = ChatStore()
PLUGINS_FILE = STORE.root / "plugins.json"
PLUGINS_SEED_FILE = STORE.root / ".plugins_seeded.json"
SYSTEM_PLUGINS_DIR = pathlib.Path.home() / ".gemini" / "config" / "plugins"
CODEX_DIR = pathlib.Path.home() / ".codex"
CLAUDE_DIR = pathlib.Path.home() / ".claude"
HERMES_DIR = pathlib.Path.home() / ".hermes"
SYSTEM_PLUGIN_ALIASES = {
    "gmail": "gmail",
    "gcalendar": "google-calendar",
    "gdrive": "google-drive",
    "gdocs": "documents",
    "gsheets": "spreadsheets",
    "gslides": "presentations",
    "chrome-devtools-plugin": "chrome-browser",
}
GOOGLE_PLUGIN_IDS = {"gmail", "google-calendar", "google-drive", "documents", "spreadsheets", "presentations"}
GOOGLE_MCP_SCRIPT = pathlib.Path(__file__).resolve().parent / "google_workspace_mcp.py"
N8N_BASE_URL = "http://127.0.0.1:5678"
VALID_KINDS = ("mcp", "skill", "n8n_webhook", "shell", "prompt", "url")
DEFAULT_ICONS = {
    "mcp": "dns",
    "skill": "psychology",
    "n8n_webhook": "bolt",
    "shell": "terminal",
    "prompt": "auto_awesome",
    "url": "open_in_new",
}

DEFAULT_PLUGINS = [
    {
        "id": "github",
        "name": "GitHub",
        "description": "Triage PRs, issues, CI, and publish flows",
        "icon": "code",
        "icon_color": "#e6edf3",
        "icon_image": "assets/plugin_icons/github.svg",
        "kind": "skill",
        "target": "Use the gh CLI and git in the current workspace to handle this GitHub request concisely: {{text}}",
        "enabled": True,
    },
    {
        "id": "gmail",
        "name": "Gmail",
        "description": "Read and manage Gmail",
        "icon": "mail",
        "icon_color": "#ea4335",
        "icon_image": "assets/plugin_icons/gmail.svg",
        "kind": "skill",
        "target": "Use the installed gmail CLI to read, search, draft, or manage Gmail concisely: {{text}}",
        "enabled": True,
    },
    {
        "id": "google-calendar",
        "name": "Google Calendar",
        "description": "Manage Google Calendar events",
        "icon": "calendar_month",
        "icon_color": "#4285f4",
        "icon_image": "assets/plugin_icons/google-calendar.svg",
        "kind": "skill",
        "target": "Use the installed gcalendar CLI to view, create, or update calendar events concisely: {{text}}",
        "enabled": True,
    },
    {
        "id": "google-drive",
        "name": "Google Drive",
        "description": "Drive, Docs, Sheets or Slides",
        "icon": "add_to_drive",
        "icon_color": "#34a853",
        "icon_image": "assets/plugin_icons/google-drive.svg",
        "kind": "skill",
        "target": "Use the installed gdrive CLI (and gdocs/gsheets/gslides if needed) to handle this Drive request concisely: {{text}}",
        "enabled": True,
    },
    {
        "id": "documents",
        "name": "Documents",
        "description": "Create and edit documents",
        "icon": "description",
        "icon_color": "#4285f4",
        "icon_image": "assets/plugin_icons/documents.svg",
        "kind": "skill",
        "target": "Create or edit the requested document (via gdocs CLI or local Markdown/DOCX), save cleanly, and open if local: {{text}}",
        "enabled": True,
    },
    {
        "id": "pdf",
        "name": "PDF",
        "description": "Read, create, and verify PDFs",
        "icon": "picture_as_pdf",
        "icon_color": "#e53935",
        "icon_image": "assets/plugin_icons/pdf.svg",
        "kind": "skill",
        "target": "Read, generate, or verify the requested PDF locally using Python/pdftotext and open with xdg-open if created: {{text}}",
        "enabled": True,
    },
    {
        "id": "spreadsheets",
        "name": "Spreadsheets",
        "description": "Create and edit spreadsheets",
        "icon": "table_chart",
        "icon_color": "#34a853",
        "icon_image": "assets/plugin_icons/spreadsheets.svg",
        "kind": "skill",
        "target": "Create or edit the requested spreadsheet (via gsheets CLI or local CSV/XLSX with Python): {{text}}",
        "enabled": True,
    },
    {
        "id": "presentations",
        "name": "Presentations",
        "description": "Create and edit presentations",
        "icon": "slideshow",
        "icon_color": "#fbbc04",
        "icon_image": "assets/plugin_icons/presentations.svg",
        "kind": "skill",
        "target": "Create or edit the requested presentation (via gslides CLI or local HTML/PPTX slides and open with xdg-open): {{text}}",
        "enabled": True,
    },
    {
        "id": "chrome-browser",
        "name": "Chrome",
        "description": "Control Chrome with Chibi",
        "icon": "public",
        "icon_color": "#4285f4",
        "icon_image": "assets/plugin_icons/chrome.svg",
        "kind": "mcp",
        "target": "npx -y chrome-devtools-mcp@latest",
        "enabled": False,
    },
    {
        "id": "n8n-quick-note",
        "name": "n8n Quick Note",
        "description": "Send message or reply to n8n webhook",
        "icon": "bolt",
        "icon_color": "#ff6d5a",
        "icon_image": "assets/plugin_icons/n8n.svg",
        "kind": "n8n_webhook",
        "target": f"{N8N_BASE_URL}/webhook/chibi-note",
        "enabled": True,
    },
]


def _normalize_target(kind: str, target: str) -> str:
    t = str(target or "").strip()
    if not t:
        raise ValueError("Target cannot be empty")
    if kind == "n8n_webhook":
        if t.startswith(("http://", "https://")):
            return t
        if t.startswith("/"):
            return N8N_BASE_URL + t
        return f"{N8N_BASE_URL}/webhook/{t.lstrip('/')}"
    if kind == "url":
        if not t.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return t
    if kind == "mcp":
        spec = parse_mcp_target(t)
        return t if not t.startswith("{") else json.dumps(spec, ensure_ascii=False)
    return t


def parse_mcp_target(target: str) -> dict:
    """Parse an MCP plugin target (JSON object or command line) into {command, args, env}."""
    raw = str(target or "").strip()
    if not raw:
        raise ValueError("MCP command cannot be empty")
    if raw.startswith("{"):
        try:
            obj = json.loads(raw)
        except ValueError as exc:
            raise ValueError("Invalid MCP JSON configuration") from exc
        if not isinstance(obj, dict) or not str(obj.get("command") or "").strip():
            raise ValueError("MCP JSON must include a non-empty 'command'")
        cmd = str(obj["command"]).strip()
        args = [str(a) for a in (obj.get("args") or [])]
        env_raw = obj.get("env") or {}
        if isinstance(env_raw, dict):
            env = {str(k): str(v) for k, v in env_raw.items()}
        elif isinstance(env_raw, list):
            env = {str(item["name"]): str(item.get("value", "")) for item in env_raw if isinstance(item, dict) and item.get("name")}
        else:
            env = {}
        return {"command": cmd, "args": args, "env": env}
    try:
        parts = shlex.split(raw)
    except ValueError as exc:
        raise ValueError("Invalid MCP command syntax") from exc
    if not parts:
        raise ValueError("MCP command cannot be empty")
    return {"command": parts[0], "args": parts[1:], "env": {}}


def _seed_builtin_plugins(items: list[dict]) -> list[dict]:
    try:
        seeded = set(json.loads(PLUGINS_SEED_FILE.read_text(encoding="utf-8"))) if PLUGINS_SEED_FILE.exists() else set()
    except (OSError, ValueError):
        seeded = set()
    existing_by_id = {p.get("id"): p for p in items}
    changed = False
    for default_item in DEFAULT_PLUGINS:
        pid = default_item["id"]
        if pid not in seeded and pid not in existing_by_id:
            new_item = dict(default_item)
            items.append(new_item)
            existing_by_id[pid] = new_item
            changed = True
        elif pid in existing_by_id and default_item.get("icon_image") and not existing_by_id[pid].get("icon_image"):
            existing_by_id[pid]["icon_image"] = default_item["icon_image"]
            if default_item.get("icon_color") and not existing_by_id[pid].get("icon_color"):
                existing_by_id[pid]["icon_color"] = default_item["icon_color"]
            changed = True
        if pid not in seeded:
            seeded.add(pid)
            changed = True
    if changed:
        save_plugins(items)
        try:
            PLUGINS_SEED_FILE.parent.mkdir(parents=True, exist_ok=True)
            PLUGINS_SEED_FILE.write_text(json.dumps(sorted(seeded)), encoding="utf-8")
        except OSError:
            pass
    return items


def _discover_antigravity_plugins(plugins_dir: pathlib.Path) -> list[dict]:
    if not plugins_dir.is_dir():
        return []
    discovered = []
    for entry in sorted(plugins_dir.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir() or entry.name in SYSTEM_PLUGIN_ALIASES:
            continue
        meta = {}
        pj = entry / "plugin.json"
        if pj.is_file():
            try:
                raw = json.loads(pj.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    meta = raw
            except (OSError, ValueError):
                meta = {}
        display_name = str(meta.get("displayName") or "").strip()
        skill_files = sorted(entry.glob("skills/*/SKILL.md"))
        if not skill_files and (entry / "skills" / "SKILL.md").is_file():
            skill_files = [entry / "skills" / "SKILL.md"]

        stdio_target = None
        mcp_cfg = entry / "mcp_config.json"
        if mcp_cfg.is_file():
            try:
                cfg = json.loads(mcp_cfg.read_text(encoding="utf-8"))
                servers = cfg.get("mcpServers") if isinstance(cfg, dict) else None
                if isinstance(servers, dict):
                    for srv in servers.values():
                        if isinstance(srv, dict) and str(srv.get("command") or "").strip():
                            cmd = str(srv["command"]).strip()
                            raw_args = [str(a) for a in (srv.get("args") or [])]
                            args = [
                                str((entry / a).resolve()) if not os.path.isabs(a) and (entry / a).exists() else a
                                for a in raw_args
                            ]
                            env = srv.get("env") if isinstance(srv.get("env"), dict) else {}
                            if "${" not in cmd and not any("${" in a for a in args):
                                stdio_target = json.dumps({"command": cmd, "args": args, "env": env}, ensure_ascii=False)
                                break
            except (OSError, ValueError):
                pass

        if not display_name and not skill_files and not stdio_target:
            continue

        name = display_name or entry.name.replace("-plugin", "").replace("-", " ").replace("_", " ").title()
        desc = str(meta.get("description") or "").strip()
        if not desc:
            desc = f"Antigravity plugin ({len(skill_files)} skills)" if skill_files else "Antigravity plugin"
        slug = re.sub(r"[^a-z0-9]+", "-", entry.name.lower()).strip("-") or "ext"
        if stdio_target:
            kind, target, icon = "mcp", stdio_target, "dns"
        else:
            kind = "skill"
            target = f"Use the installed {name} plugin skills in {entry / 'skills'} to handle this concisely: {{{{text}}}}"
            icon = "extension"
        discovered.append({
            "id": f"ext-ag-{slug}",
            "name": name[:48],
            "description": desc[:80],
            "icon": icon,
            "kind": kind,
            "target": target,
            "enabled": False,
            "source": "agent",
            "agent": "antigravity",
        })
    return discovered


def _discover_codex_plugins(codex_dir: pathlib.Path) -> list[dict]:
    if not codex_dir.is_dir():
        return []
    discovered = []
    seen_slugs = set()

    cfg_path = codex_dir / "config.toml"
    if cfg_path.is_file():
        try:
            cfg = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
            for srv_name, srv in (cfg.get("mcp_servers") or {}).items():
                if not isinstance(srv, dict) or not str(srv.get("command") or "").strip():
                    continue
                slug = re.sub(r"[^a-z0-9]+", "-", srv_name.lower()).strip("-") or "mcp"
                seen_slugs.add(slug)
                target = json.dumps({
                    "command": str(srv["command"]).strip(),
                    "args": [str(a) for a in (srv.get("args") or [])],
                    "env": {str(k): str(v) for k, v in (srv.get("env") or {}).items()} if isinstance(srv.get("env"), dict) else {},
                }, ensure_ascii=False)
                discovered.append({
                    "id": f"ext-codex-mcp-{slug}",
                    "name": srv_name[:48],
                    "description": "Codex MCP server",
                    "icon": "dns",
                    "kind": "mcp",
                    "target": target,
                    "enabled": False,
                    "source": "agent",
                    "agent": "codex",
                })
        except (OSError, ValueError):
            pass

    cache_dir = codex_dir / "plugins" / "cache"
    if cache_dir.is_dir():
        by_plugin = {}
        for pj in sorted(cache_dir.glob("*/*/*/.codex-plugin/plugin.json")):
            plugin_root = pj.parent.parent
            plugin_key = plugin_root.parent.name
            by_plugin[plugin_key] = (plugin_root, pj)
        for plugin_key, (plugin_root, pj) in sorted(by_plugin.items()):
            if plugin_key in SYSTEM_PLUGIN_ALIASES or plugin_key in ("google-drive", "google-calendar", "google-contacts"):
                continue
            try:
                meta = json.loads(pj.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                meta = {}
            iface = meta.get("interface") if isinstance(meta.get("interface"), dict) else {}
            name = str(iface.get("displayName") or meta.get("name") or plugin_key).strip()
            desc = str(iface.get("shortDescription") or meta.get("description") or "Codex plugin").strip()
            slug = re.sub(r"[^a-z0-9]+", "-", plugin_key.lower()).strip("-") or "plugin"
            if slug in seen_slugs:
                continue
            seen_slugs.add(slug)
            skills_root = plugin_root / "skills"
            discovered.append({
                "id": f"ext-codex-{slug}",
                "name": name[:48],
                "description": desc[:80],
                "icon": "extension",
                "kind": "skill",
                "target": f"Use the Codex {name} plugin skills in {skills_root} to handle this concisely: {{{{text}}}}",
                "enabled": False,
                "source": "agent",
                "agent": "codex",
            })
    return discovered


def _discover_skill_dir_plugins(skills_dir: pathlib.Path, agent_id: str, prefix: str) -> list[dict]:
    if not skills_dir.is_dir():
        return []
    discovered = []
    for sk in sorted(skills_dir.rglob("SKILL.md")):
        folder = sk.parent
        if folder.name.startswith("."):
            continue
        slug = re.sub(r"[^a-z0-9]+", "-", folder.name.lower()).strip("-") or "skill"
        name = folder.name.replace("-", " ").replace("_", " ").title()
        discovered.append({
            "id": f"ext-{prefix}-{slug}",
            "name": name[:48],
            "description": f"{agent_id.title()} skill",
            "icon": "extension",
            "kind": "skill",
            "target": f"Read and follow {sk} to handle this concisely: {{{{text}}}}",
            "enabled": False,
            "source": "agent",
            "agent": agent_id,
        })
    return discovered


def discover_installed_plugins(agent_id: str = "antigravity", plugins_dir: pathlib.Path | None = None) -> list[dict]:
    """Discover plugins installed in the active agent's local registry."""
    if plugins_dir is not None:
        return _discover_antigravity_plugins(plugins_dir)
    aid = str(agent_id or "antigravity").strip().lower()
    if aid == "antigravity":
        return _discover_antigravity_plugins(SYSTEM_PLUGINS_DIR)
    if aid == "codex":
        return _discover_codex_plugins(CODEX_DIR)
    if aid == "claude":
        return _discover_skill_dir_plugins(CLAUDE_DIR / "plugins", "claude", "claude")
    if aid == "hermes":
        return _discover_skill_dir_plugins(HERMES_DIR / "skills", "hermes", "hermes")
    return []


def load_plugins(agent_id: str = "antigravity") -> list[dict]:
    if not PLUGINS_FILE.exists():
        items = [dict(p) for p in DEFAULT_PLUGINS]
        save_plugins(items)
        try:
            PLUGINS_SEED_FILE.write_text(json.dumps(sorted(p["id"] for p in DEFAULT_PLUGINS)), encoding="utf-8")
        except OSError:
            pass
    else:
        try:
            data = json.loads(PLUGINS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                items = [p for p in data if isinstance(p, dict) and p.get("id") and p.get("name")]
                items = _seed_builtin_plugins(items)
            else:
                items = [dict(p) for p in DEFAULT_PLUGINS]
        except (OSError, ValueError):
            items = [dict(p) for p in DEFAULT_PLUGINS]
    aid = str(agent_id or "antigravity").strip().lower()
    items = [p for p in items if p.get("source") != "agent" or str(p.get("agent") or "").lower() == aid]
    existing_ids = {p.get("id") for p in items}
    for ext in discover_installed_plugins(agent_id=aid):
        if ext["id"] not in existing_ids:
            items.append(ext)
            existing_ids.add(ext["id"])
    return items


def list_mcp_servers(agent_id: str = "antigravity") -> list[dict]:
    """Return ACP-formatted mcpServers entries for all enabled MCP plugins."""
    servers = []
    all_plugins = load_plugins(agent_id=agent_id)
    for plugin in all_plugins:
        if plugin.get("kind") != "mcp" or plugin.get("enabled", True) is False:
            continue
        try:
            spec = parse_mcp_target(plugin.get("target", ""))
        except ValueError:
            continue
        servers.append({
            "name": str(plugin["id"]),
            "command": spec["command"],
            "args": spec["args"],
            "env": [{"name": k, "value": v} for k, v in spec["env"].items()],
        })
    if GOOGLE_MCP_SCRIPT.is_file() and google_oauth.has_credentials():
        if any(p.get("id") in GOOGLE_PLUGIN_IDS and p.get("enabled", True) is not False for p in all_plugins):
            servers.append({
                "name": "google-workspace",
                "command": shutil.which("python3") or "python3",
                "args": [str(GOOGLE_MCP_SCRIPT)],
                "env": [],
            })
    return servers


def save_plugins(items: list[dict]) -> list[dict]:
    PLUGINS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=PLUGINS_FILE.parent, delete=False
    ) as tf:
        tmp = pathlib.Path(tf.name)
        try:
            json.dump(items, tf, ensure_ascii=False, indent=2)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(PLUGINS_FILE)
    finally:
        tmp.unlink(missing_ok=True)
    return items


def add_plugin(name: str, kind: str, target: str, description: str = "", icon: str = "") -> list[dict]:
    clean_name = str(name or "").strip()
    if not clean_name or len(clean_name) > 48:
        raise ValueError("Plugin name must be 1-48 characters")
    if kind not in VALID_KINDS:
        raise ValueError("Unknown plugin type")
    clean_target = _normalize_target(kind, target)
    items = load_plugins()
    slug_base = re.sub(r"[^a-z0-9]+", "-", clean_name.lower()).strip("-") or "plugin"
    existing_ids = {p["id"] for p in items}
    pid = slug_base
    suffix = 2
    while pid in existing_ids:
        pid = f"{slug_base}-{suffix}"
        suffix += 1
    desc = str(description or "").strip()
    if not desc:
        if kind == "n8n_webhook":
            desc = clean_target.replace(N8N_BASE_URL, "")
        elif kind == "url":
            desc = clean_target
        elif kind == "shell":
            desc = clean_target[:48]
        elif kind == "mcp":
            desc = "MCP server · " + clean_target[:42]
        elif kind == "skill":
            desc = "On-demand skill prompt"
        else:
            desc = "Run prompt template"
    items.append({
        "id": pid,
        "name": clean_name,
        "description": desc[:80],
        "icon": icon or DEFAULT_ICONS.get(kind, "extension"),
        "kind": kind,
        "target": clean_target,
        "enabled": True,
    })
    return save_plugins(items)


def toggle_plugin(plugin_id: str, agent_id: str = "antigravity") -> list[dict]:
    items = load_plugins(agent_id=agent_id)
    found = False
    for p in items:
        if p.get("id") == plugin_id:
            p["enabled"] = not bool(p.get("enabled", True))
            found = True
            break
    if not found:
        raise ValueError("Plugin not found")
    # Keep disabled non-enabled discovered agent plugins out of plugins.json
    to_save = [p for p in items if p.get("source") != "agent" or p.get("enabled") is True]
    save_plugins(to_save)
    return items


def delete_plugin(plugin_id: str) -> list[dict]:
    items = load_plugins()
    filtered = [p for p in items if p.get("id") != plugin_id]
    if len(filtered) == len(items):
        raise ValueError("Plugin not found")
    return save_plugins(filtered)


async def n8n_status() -> dict:
    installed = bool(shutil.which("n8n") or (pathlib.Path.home() / ".npm-global/bin/n8n").is_file())
    port_open = False
    running = False
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", 5678), timeout=0.25)
        writer.close()
        await writer.wait_closed()
        port_open = True
    except Exception:
        pass
    if port_open:
        running = await asyncio.to_thread(_n8n_healthcheck, N8N_BASE_URL)
    service_active = False
    try:
        proc = await asyncio.create_subprocess_exec(
            "systemctl", "--user", "is-active", "n8n.service",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), 2)
        service_active = out.decode(errors="ignore").strip() == "active"
    except Exception:
        pass
    return {
        "installed": installed,
        "running": running,
        "port_open": port_open,
        "service_active": service_active,
        "url": N8N_BASE_URL,
    }


async def control_n8n(mode: str = "toggle") -> dict:
    st = await n8n_status()
    if mode == "toggle":
        if st["running"] and not st["service_active"]:
            raise RuntimeError("n8n is running outside n8n.service; manage it where it was started")
        cmd_action = "stop" if st["service_active"] else "start"
    elif mode in ("start", "stop", "restart"):
        cmd_action = mode
    else:
        raise ValueError("Invalid n8n action")
    if cmd_action in ("start", "restart") and st["port_open"] and not st["service_active"]:
        raise RuntimeError("Port 5678 is already in use; cannot start n8n.service")
    proc = await asyncio.create_subprocess_exec(
        "systemctl", "--user", cmd_action, "n8n.service",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    _, err = await asyncio.wait_for(proc.communicate(), 10)
    if proc.returncode != 0:
        raise RuntimeError(err.decode(errors="replace").strip() or f"Failed to {cmd_action} n8n.service")
    if cmd_action in ("start", "restart"):
        for _ in range(25):
            await asyncio.sleep(0.4)
            now = await n8n_status()
            if now["running"]:
                return now
    result = await n8n_status()
    if cmd_action in ("start", "restart") and not result["running"]:
        raise RuntimeError("n8n.service started, but n8n did not become ready")
    return result


def _n8n_healthcheck(base_url: str) -> bool:
    try:
        with urllib.request.urlopen(base_url + "/healthz", timeout=1) as response:
            if response.status != 200:
                return False
            payload = json.loads(response.read(4096).decode("utf-8"))
            return isinstance(payload, dict) and payload.get("status") == "ok"
    except (OSError, ValueError, urllib.error.URLError):
        return False


def _post_webhook(url: str, payload: dict, *, managed=False) -> dict:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        opener = urllib.request.build_opener(catalog.NoRedirect()).open if managed else urllib.request.urlopen
        with opener(req, timeout=20) as resp:
            body = resp.read(128001)
            if len(body) > 128000:
                return {"ok": False, "error": "Webhook response exceeds 128 KB"}
            raw = body.decode("utf-8", errors="replace").strip()
            if not raw:
                return {"ok": True, "text": f"Webhook triggered ({resp.status})."}
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict) and isinstance(parsed.get("text"), str):
                    return {"ok": True, "text": parsed["text"]}
                return {"ok": True, "text": "```json\n" + json.dumps(parsed, ensure_ascii=False, indent=2) + "\n```"}
            except ValueError:
                return {"ok": True, "text": raw}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace").strip()
        if exc.code == 404 and "127.0.0.1:5678" in url:
            return {
                "ok": False,
                "error": f"n8n webhook 404: activate the workflow in n8n ({N8N_BASE_URL})",
            }
        return {"ok": False, "error": f"HTTP {exc.code}: {err_body[:240] or exc.reason}"}
    except urllib.error.URLError as exc:
        return {"ok": False, "error": f"Webhook unreachable: {exc.reason}"}


def list_actions() -> list[dict]:
    configured = catalog.bindings(STORE)
    actions = [
        dict(spec, provider_name=catalog.PROVIDERS[spec["provider"]][0],
             account=catalog.PROVIDERS[spec["provider"]][1] if spec["via"] == "n8n"
             or spec["provider"] == "github" and spec["id"] != "github.pr-draft" else None,
             configured=spec["via"] != "n8n" or spec["id"] in configured)
        for spec in catalog.ACTIONS.values()
    ]
    return actions + [
        {"id": p["id"], "description": p["name"], "provider_name": "Custom",
         "inputs": [{"name": "text", "type": "string", "required": False}],
         "permission": {"url": "open", "shell": "execute", "prompt": "draft", "n8n_webhook": "external"}.get(p["kind"], "custom"),
         "via": p["kind"], "account": None, "confirmation": False, "configured": True}
        for p in load_plugins() if p.get("enabled", True) and p["id"] not in catalog.ACTIONS
    ]


async def catalog_command(id, text, cwd, context=None, capture=None):
    context = context or {}
    if id == "info":
        spec = next((item for item in list_actions() if item["id"] == text.strip()), None)
        if not spec:
            raise ValueError("Unknown action. Run /plugins to list actions")
        fields = {field["name"]: "<required>" if field["required"] else "<optional>" for field in spec["inputs"]}
        lines = [spec["description"], f"Permission: {spec['permission']} · {spec['via']}",
                 f"Account: {spec['account'] or 'none'}",
                 f"Confirmation: {'required' if spec['confirmation'] else 'not required'}",
                 f"/plugin {spec['id']}" + (f" {json.dumps(fields)}" if fields else "")]
        if spec["via"] == "n8n":
            lines.append(f"/plugin connect {spec['id']} <webhook URL> [health URL]")
            lines.append('Webhook receives JSON with action, args and source. Return JSON with a text field.')
        lines.append(f"/plugin check {spec['id']}")
        return {"ok": True, "text": "\n\n".join(lines)}
    if id == "connect":
        parts = text.split()
        if len(parts) not in (2, 3):
            raise ValueError("Usage: /plugin connect <action> <webhook URL> [health URL]")
        return catalog.connect(STORE, parts[0], parts[1], parts[2] if len(parts) == 3 else "")
    if id == "check":
        return await _check_action(text.strip(), cwd)
    if id == "confirm":
        id, args, target = catalog.consume_confirmation(text.strip())
        if target and catalog.bindings(STORE).get(id, {}).get("url") != target:
            raise ValueError("Connection changed. Start the action again")
    else:
        spec = catalog.ACTIONS.get(id)
        if not spec:
            return await run_plugin(id, text, cwd=cwd, from_chat=True)
        args = catalog.parse_inputs(spec, text)
        target = catalog.bindings(STORE).get(id, {}).get("url") if spec["via"] == "n8n" else None
        if spec["via"] == "n8n" and not target:
            raise ValueError(f"No workflow connected. Run /plugin info {id}")
        if spec["confirmation"]:
            return catalog.confirm_request(id, args, target)
    if target:
        return await asyncio.to_thread(_post_webhook, target,
                                       {"action": id, "args": args, "source": "chibi-pet"}, managed=True)
    if id in BUILTIN_ACTIONS:
        return await run_builtin(id, next(iter(args.values()), ""), cwd)
    if id == "desktop.screenshot" and capture:
        result = await capture(output=context.get("output"))
        if result.get("ok"):
            return {"ok": True, "attach_image": result["path"], "text": "Screenshot attached."}
        return result
    return await catalog.run_local(id, args, STORE, cwd, context)


async def _check_action(id, cwd):
    spec = catalog.ACTIONS.get(id)
    if spec is None:
        item = next((p for p in load_plugins() if p["id"] == id and p.get("enabled", True)), None)
        if not item:
            raise ValueError("Unknown or disabled action")
        return {"ok": True, "text": "Custom action enabled. Check its target before running it."}
    if spec["via"] == "n8n":
        connection = catalog.bindings(STORE).get(id)
        if not connection:
            raise ValueError(f"No workflow connected. Run /plugin info {id}")
        if not connection.get("health"):
            return {"ok": True, "text": "Webhook configured. Add a separate health URL to verify the connection without invoking it."}
        if not await asyncio.to_thread(catalog.health_probe, connection["health"]):
            raise ValueError("The configured health endpoint failed")
        return {"ok": True, "text": "The configured health endpoint responded successfully."}
    if id == "github.pr-draft":
        await catalog.command("git", "rev-parse", "--is-inside-work-tree", cwd=cwd)
    elif spec["provider"] == "github":
        await catalog.command("gh", "auth", "status")
        await catalog.command("gh", "repo", "view", "--json", "nameWithOwner", cwd=cwd)
    elif spec["provider"] == "files":
        catalog._workspace(cwd)
        if id != "files.find" and not shutil.which("pdftotext"):
            return {"ok": True, "text": "Workspace accessible. Install pdftotext for PDF support."}
    elif id == "browser.search":
        return {"ok": True, "text": "Search is available. The browser opens if the hosted search cannot answer."}
    elif id == "desktop.screenshot" and not shutil.which("grim"):
        raise ValueError("Install grim to capture screenshots")
    elif id in {"desktop.open", "desktop.focus"} and not shutil.which("gio" if id == "desktop.open" else "hyprctl"):
        raise ValueError("The desktop command required by this action is unavailable")
    elif id in {"desktop.windows", "desktop.volume", "desktop.music"}:
        await catalog.run_local(id, {}, STORE, cwd, {})
    return {"ok": True, "text": "Action is available locally."}


async def run_plugin(plugin_id: str, text: str = "", last_message: str = "", cwd: str = "", *, from_chat: bool = False, agent_id: str = "antigravity") -> dict:
    if from_chat and plugin_id in BUILTIN_ACTIONS:
        return await run_builtin(plugin_id, text, cwd)
    items = load_plugins(agent_id=agent_id)
    plugin = next((p for p in items if p.get("id") == plugin_id), None)
    if not plugin:
        raise ValueError("Plugin not found")
    if plugin.get("enabled", True) is False:
        raise ValueError("Plugin is disabled")
    kind = plugin.get("kind")
    target = plugin.get("target", "")

    if kind == "url":
        return {"ok": True, "open_url": target, "text": f"Opening {plugin['name']}…"}

    if kind in ("prompt", "skill"):
        if plugin.get("id") == "github" and shutil.which("gh"):
            chk = await asyncio.create_subprocess_exec(
                "gh", "auth", "status",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            await chk.communicate()
            if chk.returncode != 0:
                await asyncio.create_subprocess_exec(
                    "gh", "auth", "login", "--web", "--git-protocol", "https",
                    stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
                )
                return {
                    "ok": True,
                    "open_url": "https://github.com/login/device",
                    "text": "GitHub CLI is not logged in. Opened browser login (gh auth login --web); complete it and click GitHub again.",
                }
        if plugin.get("id") in GOOGLE_PLUGIN_IDS and not google_oauth.has_credentials():
            if google_oauth.CLIENT_FILE.is_file():
                await asyncio.create_subprocess_exec(
                    shutil.which("python3") or "python3", str(pathlib.Path(__file__).resolve().parent / "google_oauth.py"), "login",
                    stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
                )
                return {
                    "ok": True,
                    "text": "Opened Google sign-in in your browser. Confirm access and click the plugin again.",
                }
            if str(agent_id or "antigravity").lower() != "antigravity":
                urls = {
                    "gmail": "https://mail.google.com",
                    "google-calendar": "https://calendar.google.com",
                    "google-drive": "https://drive.google.com",
                    "documents": "https://docs.google.com",
                    "spreadsheets": "https://sheets.google.com",
                    "presentations": "https://slides.google.com",
                }
                url = urls.get(plugin.get("id"), "https://drive.google.com")
                q = (text or last_message or "").strip()
                return {
                    "ok": True,
                    "fill_prompt": f"Use Chrome DevTools MCP (or open {url}) in the user's already signed-in browser session to handle this concisely: {q}",
                }
        filled = target.replace("{{text}}", text or last_message or "")
        return {"ok": True, "fill_prompt": filled}

    if kind == "mcp":
        prompt_text = text.strip() if text and text.strip() else f"[{plugin['name']}] "
        return {"ok": True, "fill_prompt": prompt_text}

    if kind == "n8n_webhook":
        payload = {
            "text": text,
            "reply": last_message,
            "cwd": cwd,
            "plugin": plugin["id"],
            "source": "chibi-pet",
        }
        if from_chat:
            payload = {key: payload[key] for key in ("text", "plugin", "source")}
        return await asyncio.to_thread(_post_webhook, target, payload)

    if kind == "shell":
        env = dict(os.environ)
        env["CHIBI_TEXT"] = text
        env["CHIBI_REPLY"] = last_message
        work_dir = cwd if cwd and os.path.isdir(cwd) else str(pathlib.Path.home())
        proc = await asyncio.create_subprocess_exec(
            "bash", "-lc", target,
            cwd=work_dir, env=env,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            out, err = await asyncio.wait_for(proc.communicate(), 20)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise RuntimeError("Plugin command timed out after 20s")
        stdout_txt = out.decode("utf-8", errors="replace").strip()
        stderr_txt = err.decode("utf-8", errors="replace").strip()
        if proc.returncode != 0:
            raise RuntimeError(stderr_txt or stdout_txt or f"Exit code {proc.returncode}")
        return {"ok": True, "text": stdout_txt or f"{plugin['name']} finished."}

    raise ValueError("Unsupported plugin kind")
