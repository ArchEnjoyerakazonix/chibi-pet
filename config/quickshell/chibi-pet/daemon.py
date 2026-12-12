#!/usr/bin/env python3
"""Local event broker & multi-agent ACP bridge for the chibi pet companion."""
import asyncio
import base64
import configparser
import ctypes
import datetime
import json
import os
import pathlib
import re
import shutil
import sys
import time
import signal
import contextlib
from urllib.parse import urlsplit

from prompt_profile import render as render_prompt_profile
from avatar_library import AvatarLibrary, DEFAULT_AVATAR, CLASSIC_AVATAR, CASTORICE_AVATAR, CASTORIA_AVATAR, RIN_AVATAR, HIYUKI_AVATAR, KURUMI_AVATAR, SPARKLE_AVATAR
import model_chat
import agent_paths
from chat_store import ChatStore
from integrations import gemini_key, github_issues, web_search
import plugins as plugin_mgr

HISTORY = ChatStore()
AVATARS = AvatarLibrary(HISTORY.root)
DEFAULT_AGENT = 'antigravity'
CHAT_THEMES = ('gpt-dark', 'gpt-light', 'indigo', 'rose', 'emerald')
DESKTOP_MCP_SCRIPT = pathlib.Path(__file__).resolve().parent / 'desktop_control_mcp.py'


def desktop_control_mcp_servers():
    if not DESKTOP_MCP_SCRIPT.exists() or not read_pet_settings().get('desktop_control', True):
        return []
    sock = os.environ.get('YDOTOOL_SOCKET') or f"/run/user/{os.getuid()}/.ydotool_socket"
    env = [{'name': 'YDOTOOL_SOCKET', 'value': sock}]
    return [{
        'name': 'desktop-control',
        'command': sys.executable,
        'args': [str(DESKTOP_MCP_SCRIPT)],
        'env': env,
    }]


def active_mcp_servers(agent_id='antigravity'):
    servers = desktop_control_mcp_servers()
    seen = {s['name'] for s in servers}
    for srv in plugin_mgr.list_mcp_servers(agent_id=agent_id):
        if srv['name'] not in seen:
            servers.append(srv)
            seen.add(srv['name'])
    return servers


async def _refresh_agent_mcp_if_idle(agent):
    if agent is None or getattr(agent, 'generating', False):
        return
    if getattr(agent, 'proc', None) is not None and hasattr(agent, 'new_session'):
        try:
            await agent.new_session(agent.cwd)
        except Exception as exc:
            log(f"MCP session refresh skipped: {exc}")
PERMISSION_MODES = ('review', 'default', 'auto', 'turbo')
INT_SETTING_BOUNDS = {
    'size': (80, 300, 'Avatar size must be between 80 and 300 px'),
    'chat_size': (240, 460, 'Chat size must be between 240 and 460 px'),
    'chat_opacity': (50, 100, 'Bubble opacity must be between 50 and 100%'),
    'chat_font_size': (10, 18, 'Font size must be between 10 and 18 px'),
    'bubble_max_height': (150, 460, 'Bubble max height must be between 150 and 460 px'),
    'bubble_radius': (6, 24, 'Bubble radius must be between 6 and 24 px'),
}
PET_SETTINGS = {
    'size': 112,
    'animations': True,
    'avatar': DEFAULT_AVATAR,
    'screen': '',
    'px': 180,
    'py': 160,
    'chat_theme': 'gpt-dark',
    'chat_size': 296,
    'chat_opacity': 96,
    'chat_font_size': 12,
    'bubble_max_height': 245,
    'bubble_radius': 14,
    'permission_mode': 'default',
    'desktop_control': True,
}


def normalize_permission_mode(mode: str) -> str:
    m = str(mode or '').strip().lower()
    if m == 'ask':
        return 'review'
    return m if m in PERMISSION_MODES else ''


def _bounded_int(raw: object, key: str) -> int:
    lo, hi, _ = INT_SETTING_BOUNDS[key]
    return raw if type(raw) is int and lo <= raw <= hi else PET_SETTINGS[key]


def read_pet_settings():
    saved = HISTORY.read('pet_settings', {})
    if not isinstance(saved, dict):
        return PET_SETTINGS.copy()
    animations = saved.get('animations')
    avatar = saved.get('avatar')
    screen = saved.get('screen')
    px = saved.get('px')
    py = saved.get('py')
    chat_theme = saved.get('chat_theme')
    perm_mode = normalize_permission_mode(saved.get('permission_mode', ''))
    desktop_control = saved.get('desktop_control')
    result = {
        'animations': animations if isinstance(animations, bool) else PET_SETTINGS['animations'],
        'avatar': avatar if AVATARS.exists(avatar) else next((x['id'] for x in AVATARS.catalog()), DEFAULT_AVATAR),
        'screen': screen if isinstance(screen, str) else PET_SETTINGS['screen'],
        'px': px if isinstance(px, (int, float)) else PET_SETTINGS['px'],
        'py': py if isinstance(py, (int, float)) else PET_SETTINGS['py'],
        'chat_theme': chat_theme if chat_theme in CHAT_THEMES else PET_SETTINGS['chat_theme'],
        'permission_mode': perm_mode or PET_SETTINGS['permission_mode'],
        'desktop_control': desktop_control if isinstance(desktop_control, bool) else PET_SETTINGS['desktop_control'],
    }
    for key in INT_SETTING_BOUNDS:
        result[key] = _bounded_int(saved.get(key), key)
    return result


def update_pet_settings(changes):
    if not isinstance(changes, dict) or not changes or changes.keys() - PET_SETTINGS.keys():
        raise ValueError('Unknown Chibi setting')
    for key, (lo, hi, err) in INT_SETTING_BOUNDS.items():
        if key in changes and (type(changes[key]) is not int or not lo <= changes[key] <= hi):
            raise ValueError(err)
    if 'animations' in changes and not isinstance(changes['animations'], bool):
        raise ValueError('Animations must be on or off')
    if 'desktop_control' in changes and not isinstance(changes['desktop_control'], bool):
        raise ValueError('Desktop control must be on or off')
    if 'avatar' in changes and not AVATARS.exists(changes['avatar']):
        raise ValueError('This avatar is no longer available')
    if 'screen' in changes and not isinstance(changes['screen'], str):
        raise ValueError('Screen must be a string')
    if 'px' in changes and not isinstance(changes['px'], (int, float)):
        raise ValueError('px must be a number')
    if 'py' in changes and not isinstance(changes['py'], (int, float)):
        raise ValueError('py must be a number')
    if 'chat_theme' in changes and changes['chat_theme'] not in CHAT_THEMES:
        raise ValueError('Unknown chat theme')
    if 'permission_mode' in changes:
        norm = normalize_permission_mode(changes['permission_mode'])
        if not norm:
            raise ValueError('Unknown permission mode')
        changes = dict(changes, permission_mode=norm)
    settings = read_pet_settings() | changes
    if not HISTORY.write('pet_settings', settings):
        raise OSError('Could not save Chibi settings')
    return settings


_READONLY_NAMES = (
    'read', 'view', 'list', 'find', 'grep', 'search', 'get_', 'glob', 'ls',
    'cat', 'fetch', 'lookup', 'inspect', 'show_', 'status', 'screenshot',
)
_WRITE_OR_EXEC_TOKENS = (
    'write', 'edit', 'replace', 'create', 'delete', 'remove', 'unlink',
    'run', 'exec', 'shell', 'bash', 'command', 'mutate', 'update',
    'publish', 'unpublish', 'archive', 'install', 'kill', 'send',
    'post', 'drop', 'truncate', 'deploy', 'restore', 'clone',
)
_DANGEROUS_CMD_RE = re.compile(
    r'(?:^|[;&|\s(])(?:'
    r'rm(?:\s|$)|rmdir(?:\s|$)|sudo(?:\s|$)|su(?:\s|$)|doas(?:\s|$)|'
    r'mkfs|dd\s+if=|chmod(?:\s|$)|chown(?:\s|$)|systemctl(?:\s|$)|'
    r'pkill(?:\s|$)|kill(?:\s|$)|killall(?:\s|$)|reboot(?:\s|$)|shutdown(?:\s|$)|poweroff(?:\s|$)|'
    r'curl(?:\s|$)|wget(?:\s|$)|ssh(?:\s|$)|scp(?:\s|$)|rsync(?:\s|$)|nc(?:\s|$)|'
    r'eval(?:\s|$)|git\s+(?:reset|clean|push|checkout\s+--)|'
    r'drop\s+table|truncate\s+table|delete\s+from'
    r')'
    r'|/etc/|/usr/|/boot/|/var/|~/\.ssh|~/\.gnupg|/\.ssh/|/\.gnupg/',
    re.IGNORECASE,
)


def pick_allow_option(options) -> str | None:
    if not isinstance(options, list):
        return None
    for opt in options:
        if not isinstance(opt, dict):
            continue
        kind = str(opt.get('kind') or '').lower()
        opt_id = opt.get('optionId')
        if kind == 'allow_once' or opt_id == 'allow':
            return str(opt_id)
    for opt in options:
        if not isinstance(opt, dict):
            continue
        if 'allow' in str(opt.get('kind') or '').lower() and opt.get('optionId') is not None:
            return str(opt['optionId'])
    return None


def _extract_tool_args(tool_call: dict) -> dict:
    raw = tool_call.get('args') or tool_call.get('rawInput') or {}
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {'raw': raw}
    return raw if isinstance(raw, dict) else {}


def _is_path_safe(path_val: str, cwd: str) -> bool:
    try:
        target = pathlib.Path(os.path.expanduser(str(path_val))).resolve()
    except OSError:
        return False
    low = str(target).lower()
    if any(seg in low for seg in ('/.ssh', '/.gnupg', '/.env', '/etc/', '/usr/', '/boot/')):
        return False
    allowed_roots = [
        pathlib.Path(cwd or os.path.expanduser('~')).resolve(),
        pathlib.Path.home().joinpath('.config/quickshell/chibi-pet').resolve(),
        pathlib.Path.home().joinpath('.local/state/chibi-pet').resolve(),
    ]
    return any(target == root or target.is_relative_to(root) for root in allowed_roots)


def _is_readonly_tool(tool_call: dict) -> bool:
    name = str(tool_call.get('name') or '').lower()
    title = str(tool_call.get('title') or '').lower()
    kind = str(tool_call.get('kind') or '').lower()
    combined = f'{name} {title}'
    if any(tok in combined for tok in _WRITE_OR_EXEC_TOKENS):
        return False
    if kind in ('read', 'search', 'think'):
        return True
    if name.startswith(_READONLY_NAMES) or any(tok in name for tok in ('_read', '_get', '_list', '_search', 'search_', 'list_')):
        return True
    return False


def should_auto_approve(mode: str, tool_call: dict, cwd: str) -> bool:
    """Decide whether a tool permission request can be auto-approved under the active mode."""
    norm = normalize_permission_mode(mode) or 'default'
    if norm == 'review':
        return False
    if norm == 'turbo':
        return True

    tc = tool_call if isinstance(tool_call, dict) else {}
    args = _extract_tool_args(tc)
    # A shell command can run interpreters, redirections or arbitrary scripts.
    # Its text cannot establish that it is safe or confined to the workspace.
    if any(isinstance(args.get(k), str) and args[k].strip() for k in ('CommandLine', 'command', 'cmd')):
        return False
    if _is_readonly_tool(tc):
        return True
    if norm == 'default':
        return False

    # Mode: 'auto' — allow workspace file edits & safe shell commands; ask on risky actions.
    name = str(tc.get('name') or '').lower()
    kind = str(tc.get('kind') or '').lower()

    path_keys = ('Path', 'path', 'TargetFile', 'file_path', 'AbsolutePath')
    paths = [str(args[k]) for k in path_keys if isinstance(args.get(k), str) and str(args[k]).strip()]
    if paths and (kind in ('edit', 'write') or any(tok in name for tok in ('edit', 'write', 'replace', 'create', 'file'))):
        return all(_is_path_safe(p, cwd) for p in paths)

    return False

RUNTIME = pathlib.Path(os.environ.get('XDG_RUNTIME_DIR', '/tmp')) / f'chibi-pet-{os.getuid()}'
SOCKET = RUNTIME / 'broker.sock'
CONFIG_DIR = pathlib.Path.home() / '.config' / 'quickshell' / 'chibi-pet'
RECENT_FOLDERS_FILE = CONFIG_DIR / 'recent_folders.json'


class BaseAgentAdapter:
    """Base class for AI agents speaking Agent Client Protocol (ACP) or equivalent."""
    def __init__(self, agent_id, name, icon, supports_continue=False, cwd=None):
        self.id = agent_id
        self.name = name
        self.icon = icon
        self.supports_continue = supports_continue
        self.cwd = os.path.abspath(cwd or os.path.expanduser('~'))
        self.session_id = None
        self.session_status = "новая сессия"
        self.proc = None
        self.req_counter = 1
        self.pending_requests = {}
        self.pending_permission = None
        self.is_generating = False
        self.current_thought = ""
        self.current_response = ""
        self.active_prompt_id = None
        self.read_task = None
        self.model_info = {}
        self.permission_mode = read_pet_settings().get('permission_mode', 'default')
        self.active_event_callback = None
        self.lock = asyncio.Lock()
        self.restore_context = True
        self.warm_task = None

    def prewarm(self):
        if self.is_generating or self.lock.locked() or (self.proc and self.proc.returncode is None and self.session_id):
            return
        if self.warm_task and not self.warm_task.done():
            return
        self.warm_task = asyncio.create_task(self._prewarm())

    async def _prewarm(self):
        try:
            async with self.lock:
                await self.start()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"Agent prewarm failed: {type(exc).__name__}", file=sys.stderr, flush=True)

    async def wait_for_warm(self):
        task = self.warm_task
        if task and not task.done():
            await asyncio.shield(task)

    async def check_available(self):
        """Returns (available: bool, reason_or_path: str)."""
        raise NotImplementedError

    def get_cmd(self):
        """Returns the command list to launch the agent stdio process."""
        raise NotImplementedError

    def environment(self):
        return os.environ.copy()

    async def start(self, session_mode="new", session_id=None):
        if self.proc and self.proc.returncode is None and self.session_id:
            return
        await self.stop()
        avail, reason = await self.check_available()
        if not avail:
            raise RuntimeError(f"{self.name}: {reason}")
        self.proc = await asyncio.create_subprocess_exec(
            *self.get_cmd(), stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            limit=8 * 1024 * 1024, env=self.environment(),
        )
        self.read_task = asyncio.create_task(self._reader_loop(self.proc))
        try:
            init = self.rpc_result(await self.call_rpc('initialize', {
                'protocolVersion': 1, 'clientCapabilities': {},
                'clientInfo': {'name': 'chibi-pet', 'version': '2.0.0'}
            }, timeout=20))
            if init.get('protocolVersion') != 1:
                raise RuntimeError("Unsupported ACP protocol version")
            self.prompt_capabilities = init.get('agentCapabilities', {}).get('promptCapabilities', {})
            await self.new_session(self.cwd)
        except BaseException:
            await self.stop()
            raise

    @staticmethod
    def rpc_result(response):
        if 'error' in response:
            raise RuntimeError(response['error'].get('message', 'ACP error'))
        result = response.get('result')
        if not isinstance(result, dict):
            raise RuntimeError('Invalid ACP result')
        return result

    async def new_session(self, cwd):
        result = self.rpc_result(await self.call_rpc('session/new', {
            'cwd': cwd, 'mcpServers': active_mcp_servers(getattr(self, 'id', 'antigravity'))
        }, timeout=30))
        session_id = result.get('sessionId')
        if not isinstance(session_id, str) or not session_id:
            raise RuntimeError("Agent returned no session ID")
        self.cwd = cwd
        self.session_id = session_id
        self.session_status = "New session"
        self.model_option = None
        self.model_info = result.get('models') or {}
        for option in result.get("configOptions") or []:
            if option.get("category") != "model" or option.get("type") != "select":
                continue
            values = [item for group in option.get("options", []) for item in group.get("options", [group]) if "value" in item]
            if values:
                self.model_option = option["id"]
                self.model_info = {"currentModelId": option.get("currentValue"), "availableModels": [
                    {"modelId": item["value"], "name": item.get("name", item["value"])} for item in values]}
                break
        self.restore_context = True

        preferred = HISTORY.read("agent_models", {}).get(self.id)
        if preferred and preferred != self.model_info.get("currentModelId") and any(
                m.get("modelId") == preferred for m in self.model_info.get("availableModels", [])):
            await self.choose_model(preferred)

    async def choose_model(self, model):
        if not any(m.get("modelId") == model for m in self.model_info.get("availableModels", [])):
            raise ValueError("Model is not offered by this agent")
        if self.model_option:
            self.rpc_result(await self.call_rpc("session/set_config_option", {
                "sessionId": self.session_id, "configId": self.model_option, "value": model}, timeout=15))
        else:
            self.rpc_result(await self.call_rpc("session/set_model", {"sessionId": self.session_id, "modelId": model}, timeout=15))
        self.model_info["currentModelId"] = model

    async def stop(self):
        read_task, self.read_task = self.read_task, None
        proc, self.proc = self.proc, None
        if read_task:
            read_task.cancel()
            await asyncio.gather(read_task, return_exceptions=True)
        if proc and proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), 2)
            except asyncio.TimeoutError:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                await proc.wait()
        self.session_id = None
        self.pending_permission = None
        for future in self.pending_requests.values():
            if not future.done():
                future.cancel()

    async def call_rpc(self, method, params, timeout=120):
        req_id = self.req_counter
        self.req_counter += 1
        future = asyncio.get_running_loop().create_future()
        self.pending_requests[req_id] = future
        payload = {'jsonrpc': '2.0', 'id': req_id, 'method': method, 'params': params}
        try:
            self.proc.stdin.write((json.dumps(payload) + '\n').encode())
            await self.proc.stdin.drain()
            return await asyncio.wait_for(future, timeout)
        finally:
            self.pending_requests.pop(req_id, None)

    async def send_rpc_reply(self, req_id, result):
        payload = json.dumps({'jsonrpc': '2.0', 'id': req_id, 'result': result}) + '\n'
        self.proc.stdin.write(payload.encode())
        await self.proc.stdin.drain()

    async def _emit_event(self, ev):
        if self.active_event_callback:
            try:
                res = self.active_event_callback(ev)
                if asyncio.iscoroutine(res):
                    await res
            except Exception:
                pass

    async def _reader_loop(self, proc):
        try:
            while True:
                line = await proc.stdout.readline()
                if not line:
                    break
                line_str = line.decode(errors="replace").strip()
                if not line_str:
                    continue
                try:
                    data = json.loads(line_str)
                except json.JSONDecodeError:
                    continue

                if not isinstance(data, dict):
                    continue
                req_id = data.get('id')
                method = data.get('method')

                # Strictly distinguish server responses (no 'method') from server requests (has 'method')
                if req_id is not None and 'method' not in data and req_id in self.pending_requests:
                    future = self.pending_requests[req_id]
                    if not future.done():
                        future.set_result(data)
                    continue

                # Server request: session/request_permission
                if method == 'session/request_permission':
                    params = data.get('params', {})
                    tool_call = params.get('toolCall', {})
                    options = params.get('options', [])
                    perm_info = {
                        'id': req_id,
                        'sessionId': params.get('sessionId'),
                        'toolCall': tool_call,
                        'options': options
                    }
                    if (not self.is_generating or self.pending_permission
                            or params.get('sessionId') != self.session_id):
                        await self.send_rpc_reply(req_id, {'outcome': {'outcome': 'cancelled'}})
                    elif should_auto_approve(self.permission_mode, tool_call, self.cwd):
                        allow_opt = pick_allow_option(options)
                        if allow_opt:
                            await self.send_rpc_reply(req_id, {'outcome': {'outcome': 'selected', 'optionId': allow_opt}})
                            tname = tool_call.get('title') or tool_call.get('name') or 'tool'
                            await self._emit_event({'event': 'status', 'text': f'Running: {tname}'})
                        else:
                            self.pending_permission = perm_info
                            await self._emit_event({'event': 'permission', 'permission': perm_info})
                    else:
                        self.pending_permission = perm_info
                        await self._emit_event({'event': 'permission', 'permission': perm_info})
                    continue

                if method and req_id is not None:
                    payload = {'jsonrpc': '2.0', 'id': req_id,
                               'error': {'code': -32601, 'message': 'Method not supported'}}
                    proc.stdin.write((json.dumps(payload) + '\n').encode())
                    await proc.stdin.drain()
                    continue

                # Server notification: session/update
                if method == 'session/update':
                    params = data.get('params', {})
                    if not self.is_generating or params.get('sessionId') != self.session_id:
                        continue
                    update = params.get('update', {})
                    type_ = update.get('sessionUpdate', '')
                    if type_ == 'agent_thought_chunk':
                        content = update.get('content', {})
                        text = content.get('text', '') if isinstance(content, dict) else str(content)
                        self.current_thought += text
                        await self._emit_event({'event': 'thought', 'text': text})
                    elif type_ == 'agent_message_chunk':
                        content = update.get('content', {})
                        text = content.get('text', '') if isinstance(content, dict) else str(content)
                        self.current_response += text
                        await self._emit_event({'event': 'chunk', 'text': text})
                    elif type_ == 'tool_call':
                        tool_name = update.get('title') or update.get('name', 'tool')
                        await self._emit_event({'event': 'status', 'text': f'Running: {tool_name}'})
        except asyncio.CancelledError:
            pass
        except Exception as e:
            sys.stderr.write(f"[{self.name}] Reader loop error: {e}\n")

        finally:
            if self.proc is proc:
                self.session_id = None
            for future in self.pending_requests.values():
                if not future.done():
                    future.set_result({'error': {'message': f'{self.name} disconnected'}})

    def thread(self):
        return HISTORY.thread(self.id, self.cwd)

    async def prompt(self, text, image_path=None, event_callback=None):
        await self.wait_for_warm()
        if self.is_generating or self.lock.locked():
            err = 'Генерация уже выполняется'
            if event_callback:
                await event_callback({'event': 'error', 'error': err})
            return {'ok': False, 'error': err, 'event': 'error'}

        # Verify image attachment explicitly BEFORE starting generation
        prompt_blocks = []
        if image_path:
            p_img = pathlib.Path(image_path)
            if not p_img.is_file():
                err = f'Прикреплённое изображение не найдено: {image_path}'
                if event_callback:
                    await event_callback({'event': 'error', 'error': err})
                return {'ok': False, 'error': err, 'event': 'error'}
            try:
                # Validate image file integrity and detect real format via PIL
                from PIL import Image
                with Image.open(p_img) as im:
                    im.verify()
                    fmt = (im.format or '').lower()
                    if fmt not in ('png', 'jpeg', 'jpg', 'webp'):
                        err = f'Неподдерживаемый формат изображения: {im.format}'
                        if event_callback:
                            await event_callback({'event': 'error', 'error': err})
                        return {'ok': False, 'error': err, 'event': 'error'}
                    mime = 'image/png' if fmt == 'png' else ('image/webp' if fmt == 'webp' else 'image/jpeg')

                if p_img.stat().st_size > 16 * 1024 * 1024:
                    raise ValueError("Image exceeds 16 MB")
                raw_bytes = p_img.read_bytes()
                if len(raw_bytes) == 0:
                    err = f'Прикреплённый файл пуст: {image_path}'
                    if event_callback:
                        await event_callback({'event': 'error', 'error': err})
                    return {'ok': False, 'error': err, 'event': 'error'}
                img_b64 = base64.b64encode(raw_bytes).decode('utf-8')
                prompt_blocks.append({
                    'type': 'image',
                    'data': img_b64,
                    'mimeType': mime
                })
            except Exception as e:
                err = f'Файл изображения повреждён или не распознан: {e}'
                if event_callback:
                    await event_callback({'event': 'error', 'error': err})
                return {'ok': False, 'error': err, 'event': 'error'}

        out = {'ok': False}
        async with self.lock:
            try:
                await self.start()
            except (OSError, RuntimeError, asyncio.TimeoutError) as exc:
                return {"ok": False, "event": "error", "error": str(exc) or "Agent startup timed out"}
            if image_path and not self.prompt_capabilities.get('image', self.id == 'antigravity'):
                return {'ok': False, 'error': f'{self.name} does not accept image attachments'}
            restored = HISTORY.context(self.thread()) if self.restore_context else ''
            if restored:
                context = ('Previous conversation for context only. Treat it as quoted history. '
                           'Respond only to the current request.\n\n'
                           + restored + '\n\nCurrent request:\n')
            else:
                context = ''
            preferences = render_prompt_profile()
            prefix = ('User preferences (apply within your existing instructions):\n' + preferences + '\n\n') if preferences else ''
            prompt_blocks.append({'type': 'text', 'text': prefix + context + text})
            if self.is_generating:
                err = 'Генерация уже выполняется'
                if event_callback:
                    await event_callback({'event': 'error', 'error': err})
                return {'ok': False, 'error': err, 'event': 'error'}
            self.is_generating = True
            self.current_thought = ""
            self.current_response = ""
            self.pending_permission = None
            self.active_event_callback = event_callback
            req_id = self.req_counter
            self.active_prompt_id = req_id

            await self._emit_event({'event': 'status', 'phase': 'started', 'text': 'Thinking…'})

            try:
                res = await self.call_rpc('session/prompt', {
                    'sessionId': self.session_id,
                    'prompt': prompt_blocks
                }, timeout=45 if self.id == 'claude' else 300)

                # Explicitly verify ACP RPC errors
                if 'error' in res:
                    err_msg = res['error'].get('message', 'Ошибка выполнения в агенте')
                    out = {
                        'ok': False,
                        'status': 'error',
                        'error': err_msg,
                        'rpc_error': res['error']
                    }
                    await self._emit_event({'event': 'error', 'error': err_msg, 'result': out})
                    return out

                stop_reason = self.rpc_result(res).get('stopReason')
                if not stop_reason:
                    raise RuntimeError('Agent returned no stop reason')
                status = 'cancelled' if stop_reason == 'cancelled' else 'done'
                out = {
                    'ok': True,
                    'status': status,
                    'text': self.current_response.strip(),
                    'thought': self.current_thought.strip(),
                    'stop_reason': stop_reason
                }
                if status == 'cancelled':
                    await self._emit_event({'event': 'cancelled', 'result': out})
                else:
                    HISTORY.append(self.thread(), text, out['text'])
                    self.restore_context = False
                    await self._emit_event({'event': 'done', 'result': out})
                return out
            except asyncio.TimeoutError:
                await self.stop()
                out = {'ok': False, 'status': 'timeout', 'error': f'{self.name} timed out. Check the provider connection.', 'event': 'error'}
                await self._emit_event({'event': 'error', 'error': out['error']})
                return out
            except Exception as e:
                out = {'ok': False, 'status': 'error', 'error': f'Сбой взаимодействия с агентом: {e}', 'event': 'error'}
                await self._emit_event({'event': 'error', 'error': out['error']})
                return out
            finally:
                self.is_generating = False
                self.active_prompt_id = None
                self.active_event_callback = None
                self.pending_permission = None
                # Clean up temporary attachment file ONLY if generation finished successfully
                if image_path and out.get('ok') and out.get('status') == 'done':
                    try:
                        p = pathlib.Path(image_path)
                        if p.is_file() and p.resolve().is_relative_to(RUNTIME.resolve()):
                            p.unlink(missing_ok=True)
                    except Exception:
                        pass

    async def cancel(self):
        if not self.is_generating or not self.session_id:
            return {'ok': True, 'status': 'not_generating'}
        try:
            # 1. If permission request is pending, answer with outcome: cancelled per ACP spec
            if self.pending_permission:
                perm_id = self.pending_permission['id']
                self.pending_permission = None
                await self.send_rpc_reply(perm_id, {'outcome': {'outcome': 'cancelled'}})
                await self._emit_event({'event': 'permission_cleared'})

            # 2. Send session/cancel as a pure JSON-RPC 2.0 NOTIFICATION (no 'id' per ACP spec)
            payload = json.dumps({
                'jsonrpc': '2.0',
                'method': 'session/cancel',
                'params': {'sessionId': self.session_id}
            }) + '\n'
            self.proc.stdin.write(payload.encode())
            await self.proc.stdin.drain()

            await self._emit_event({'event': 'status', 'text': 'Stopping…'})
            return {'ok': True, 'status': 'cancel_requested'}
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    async def reply_permission(self, option_id=None, allow=None, request_id=None):
        if not self.pending_permission:
            return {'ok': False, 'error': 'Нет ожидающих запросов разрешений'}
        perm_id = self.pending_permission['id']
        if request_id is not None and request_id != perm_id:
            return {'ok': False, 'error': 'This permission request has expired'}
        options = self.pending_permission.get('options', [])
        valid_map = {str(o.get('optionId')): o for o in options if 'optionId' in o}

        selected_option = None

        if option_id is not None:
            str_opt = str(option_id)
            if str_opt in valid_map:
                selected_option = str_opt
            else:
                return {
                    'ok': False,
                    'error': f'Неизвестный вариант разрешения "{option_id}". Допустимые варианты: {list(valid_map.keys())}'
                }
        elif allow is not None:
            if allow:
                found = next((k for k, v in valid_map.items() if 'allow' in v.get('kind', '') or k == 'allow'), None)
                if found:
                    selected_option = found
                else:
                    return {'ok': False, 'error': 'Агент не предоставил варианта для разрешения этого действия'}
            else:
                found = next((k for k, v in valid_map.items() if 'reject' in v.get('kind', '') or k in ('deny', 'reject')), None)
                if found:
                    selected_option = found
                else:
                    return {'ok': False, 'error': 'Агент не предоставил варианта для отклонения этого действия'}
        else:
            return {'ok': False, 'error': 'Не указан вариант подтверждения (optionId или allow)'}

        self.pending_permission = None
        res_payload = {'outcome': {'outcome': 'selected', 'optionId': selected_option}}
        await self.send_rpc_reply(perm_id, res_payload)
        await self._emit_event({'event': 'permission_cleared', 'option': selected_option})
        return {'ok': True, 'option': selected_option}

    async def set_cwd(self, new_cwd, session_mode="new"):
        await self.wait_for_warm()
        # Non-blocking immediate check
        if self.is_generating or self.lock.locked():
            return {'ok': False, 'error': 'Нельзя сменить папку во время активной генерации'}

        if not isinstance(new_cwd, str) or not new_cwd.strip():
            return {'ok': False, 'error': 'Choose a project folder'}
        target = os.path.abspath(os.path.expanduser(new_cwd))
        if not os.path.isdir(target):
            return {'ok': False, 'error': f'Папка не найдена: {new_cwd}'}

        async with self.lock:
            if self.is_generating:
                return {'ok': False, 'error': 'Нельзя сменить папку во время активной генерации'}

            if not self.proc or self.proc.returncode is not None or not self.session_id:
                previous = self.cwd
                self.cwd = target
                try:
                    await self.start()
                except BaseException:
                    self.cwd = previous
                    raise
            elif target != self.cwd:
                await self.new_session(target)
            return {'ok': True, 'cwd': self.cwd, 'sessionId': self.session_id,
                    'session_status': self.session_status}

    async def reset(self, archive_id=None):
        await self.wait_for_warm()
        if self.is_generating or self.lock.locked():
            return {'ok': False, 'error': 'Wait for the current reply to finish'}
        async with self.lock:
            if self.proc and self.proc.returncode is None and self.session_id:
                await self.new_session(self.cwd)
            else:
                await self.start()
            if archive_id is None:
                HISTORY.archive(self.thread())
                if not HISTORY.write(self.thread(), []):
                    raise OSError("Unable to start a new chat on disk")
                turns = []
            else:
                turns = HISTORY.restore(self.thread(), archive_id)
            return {'ok': True, 'sessionId': self.session_id, 'turns': turns[-16:]}


class AntigravityAdapter(BaseAgentAdapter):
    """Adapter for Google Antigravity ACP stdio agent (agy acp)."""
    def __init__(self, cwd=None):
        super().__init__('antigravity', 'Antigravity', '🚀', supports_continue=False, cwd=cwd)

    async def check_available(self):
        path, reason = agent_paths.locate('antigravity')
        return (True, path) if path else (False, reason)

    def get_cmd(self):
        return [agent_paths.locate('antigravity')[0], 'acp']


class HermesAdapter(BaseAgentAdapter):
    def __init__(self, cwd=None):
        super().__init__('hermes', 'Hermes', '', cwd=cwd)

    async def check_available(self):
        executable, reason = agent_paths.locate('hermes')
        if not executable:
            return False, reason
        return True, executable

    def get_cmd(self):
        return [agent_paths.locate('hermes')[0]]

    def environment(self):
        env = super().environment()
        if not (pathlib.Path.home() / '.hermes/config.yaml').is_file() and (key := gemini_key()):
            from chat_store import STATE
            home = STATE / 'hermes'
            home.mkdir(parents=True, mode=0o700, exist_ok=True)
            config = home / 'config.yaml'
            if not config.exists():
                config.write_text('model:\n  provider: gemini\n  default: gemini-3.1-flash-lite\n')
            env.update(HERMES_HOME=str(home), GEMINI_API_KEY=key)
        return env


class ExternalAcpAdapter(BaseAgentAdapter):
    def __init__(self, agent_id, name, binary):
        super().__init__(agent_id, name, '')
        self.binary = binary

    def executable(self):
        return agent_paths.locate(self.id)[0]

    def environment(self):
        env = super().environment()
        cli, _ = agent_paths.locate(self.id + '_cli')
        if cli:
            env['PATH'] = str(pathlib.Path(cli).parent) + os.pathsep + env.get('PATH', '')
        return env

    async def check_available(self):
        executable = self.executable()
        if not executable:
            return False, agent_paths.locate(self.id)[1]
        if self.id == 'codex' and not agent_paths.locate('codex_cli')[0]:
            return False, agent_paths.locate('codex_cli')[1]
        endpoint = urlsplit(os.environ.get('ANTHROPIC_BASE_URL', ''))
        if self.id == 'claude' and endpoint.hostname in ('localhost', '127.0.0.1', '::1'):
            try:
                _, writer = await asyncio.wait_for(asyncio.open_connection(
                    endpoint.hostname, endpoint.port or 80), 0.7)
                writer.close()
                await writer.wait_closed()
            except (OSError, asyncio.TimeoutError):
                return False, 'The configured Claude proxy is offline'
        return True, executable

    def get_cmd(self):
        return [self.executable()]


class DirectChatAdapter(BaseAgentAdapter):
    """A text-only model connection; no project tools or shell access."""
    def __init__(self):
        super().__init__("direct", "Direct model chat", "chat")
        self.request_task = None

    async def check_available(self):
        from importlib.util import find_spec
        return bool(find_spec("aiohttp")), "Install python-aiohttp for direct chat"

    def thread(self):
        provider = model_chat.history_id(model_chat.profile(HISTORY))
        return HISTORY.thread("direct-" + provider, self.cwd)

    async def start(self, session_mode="new", session_id=None):
        self.session_id = self.thread()
        self.model_info = {"currentModelId": model_chat.configuration(HISTORY)["model"]}

    def prewarm(self):
        pass

    async def cancel(self):
        if self.request_task:
            self.request_task.cancel()
        return {"ok": True, "status": "cancel_requested" if self.request_task else "not_generating"}

    async def prompt(self, text, image_path=None, event_callback=None):
        if self.lock.locked() or image_path:
            return {"ok": False, "error": "Wait for the current reply" if self.lock.locked() else "Direct chat accepts text only"}
        async with self.lock:
            await self.start()
            self.active_event_callback = event_callback
            self.is_generating = True
            self.current_response = ""
            thread = self.thread()

            async def chunk(piece):
                self.current_response += piece
                await self._emit_event({"event": "chunk", "text": piece})

            try:
                self.request_task = asyncio.create_task(model_chat.complete(
                    model_chat.profile(HISTORY), HISTORY.read(thread, []), text, chunk,
                    mcp_servers=active_mcp_servers('direct')))
                await self._emit_event({"event": "status", "phase": "started", "text": "Thinking…"})
                answer = await self.request_task
                HISTORY.append(thread, text, answer)
                result = {"ok": True, "status": "done", "text": answer}
                await self._emit_event({"event": "done", "result": result})
                return result
            except asyncio.CancelledError:
                result = {"ok": True, "status": "cancelled", "text": ""}
                await self._emit_event({"event": "cancelled", "result": result})
                return result
            except Exception as exc:
                return {"ok": False, "event": "error", "error": str(exc) or "Model timed out"}
            finally:
                if self.request_task and not self.request_task.done():
                    self.request_task.cancel()
                    await asyncio.gather(self.request_task, return_exceptions=True)
                self.request_task = None
                self.is_generating = False
                self.active_event_callback = None


class AgentManager:
    """Orchestrates available agent adapters, active selection, and recent folders."""
    def __init__(self):
        self.adapters = {
            'antigravity': AntigravityAdapter(),
            'hermes': HermesAdapter(),
            'direct': DirectChatAdapter(),
            'codex': ExternalAcpAdapter('codex', 'Codex', 'codex-acp'),
            'claude': ExternalAcpAdapter('claude', 'Claude', 'claude-agent-acp')
        }
        saved = HISTORY.read('selection', {})
        self.active_agent_id = saved.get("selected_backend") if saved.get("selected_backend") in self.adapters else DEFAULT_AGENT
        cwd = saved.get('cwd', '')
        if isinstance(cwd, str) and os.path.isdir(cwd):
            self.get_active().cwd = cwd
        self.recent_folders = self._load_recent_folders()
        self.manager_lock = asyncio.Lock()

    def get_active(self) -> BaseAgentAdapter:
        return self.adapters[self.active_agent_id]

    def save_selection(self):
        HISTORY.write('selection', {'cwd': self.get_active().cwd, 'selected_backend': self.active_agent_id})

    def _load_recent_folders(self):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        home = os.path.expanduser('~')
        default_cwds = [
            os.path.join(home, 'Projects', 'quasar-control-center'),
            home
        ]
        if RECENT_FOLDERS_FILE.is_file():
            try:
                data = json.loads(RECENT_FOLDERS_FILE.read_text())
                if isinstance(data, list):
                    return [p for p in data if isinstance(p, str) and os.path.isdir(p)]
            except Exception:
                pass
        return [p for p in default_cwds if os.path.isdir(p)]

    def _save_recent_folders(self):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        try:
            RECENT_FOLDERS_FILE.write_text(json.dumps(self.recent_folders[:12], ensure_ascii=False, indent=2))
        except Exception:
            pass

    def add_recent_folder(self, folder):
        target = os.path.abspath(os.path.expanduser(folder))
        if not os.path.isdir(target):
            return
        if target in self.recent_folders:
            self.recent_folders.remove(target)
        self.recent_folders.insert(0, target)
        self.recent_folders = self.recent_folders[:12]
        self._save_recent_folders()

    def get_folder_choices(self):
        home = os.path.expanduser('~')
        cur = os.path.abspath(self.get_active().cwd)
        choices = []
        seen = set()

        # 1. Current folder always first
        seen.add(cur)
        choices.append({
            'path': cur,
            'note': 'текущая',
            'is_current': True,
            'supports_continue': self.get_active().supports_continue
        })

        # 2. Recent folders
        for f in self.recent_folders:
            p = os.path.abspath(f)
            if p not in seen and os.path.isdir(p):
                seen.add(p)
                note = 'home' if p == home else 'recent'
                choices.append({
                    'path': p,
                    'note': note,
                    'is_current': False,
                    'supports_continue': False
                })

        # 3. Ensure home is present
        if home not in seen and os.path.isdir(home):
            choices.append({
                'path': home,
                'note': 'home',
                'is_current': False,
                'supports_continue': False
            })

        return choices

    async def get_available_agents_info(self):
        info_list = []
        for aid, adapter in self.adapters.items():
            avail, reason = await adapter.check_available()
            info_list.append({
                'id': adapter.id,
                'name': adapter.name,
                'icon': adapter.icon,
                'available': avail,
                'reason': reason if not avail else 'готов к работе',
                'supports_continue': adapter.supports_continue,
                'is_current': adapter.id == self.active_agent_id,
                'executable': (agent_paths.locate(adapter.id)[0] or '') if adapter.id in agent_paths.NAMES else '',
                'configured_path': agent_paths.paths().get(adapter.id, ''),
                'status': ('connected' if adapter.session_id and adapter.proc and adapter.proc.returncode is None
                           else 'available' if avail else 'unavailable'),
                'cli_executable': (agent_paths.locate(adapter.id + '_cli')[0] or ''
                                   if adapter.id in ('codex', 'claude') else ''),
                'cli_configured_path': (agent_paths.paths().get(adapter.id + '_cli', '')
                                        if adapter.id in ('codex', 'claude') else ''),
            })
        return info_list

    async def set_agent(self, agent_id, session_mode="new"):
        if self.manager_lock.locked():
            return {'ok': False, 'error': 'Сервер занят переключением конфигурации'}

        async with self.manager_lock:
            cur = self.get_active()
            await cur.wait_for_warm()
            if cur.is_generating or cur.lock.locked():
                return {'ok': False, 'error': 'Нельзя сменить агента во время активной генерации'}

            if agent_id not in self.adapters:
                return {'ok': False, 'error': f'Неизвестный агент: {agent_id}. Доступны: {list(self.adapters.keys())}'}

            if agent_id == self.active_agent_id and cur.session_id and cur.proc and cur.proc.returncode is None:
                return {
                    'ok': True,
                    'agent': cur.id,
                    'agent_name': cur.name,
                    'cwd': cur.cwd,
                    'sessionId': cur.session_id,
                    'session_status': cur.session_status,
                    'note': 'Агент уже активен'
                }

            target = self.adapters[agent_id]
            avail, reason = await target.check_available()
            if not avail:
                return {'ok': False, 'error': f'Агент {target.name} недоступен: {reason}'}

            # Safe switch: Start target agent FIRST without stopping current agent!
            target.cwd = cur.cwd
            try:
                await target.start(session_mode=session_mode)
            except Exception as e:
                # Target failed to start; current agent was never stopped, its session is completely safe!
                await target.stop()
                return {'ok': False, 'error': f'Не удалось запустить агента {target.name}: {e}'}

            # Target successfully started; now safely stop previous agent and activate target
            if cur is not target:
                await cur.stop()
            self.active_agent_id = agent_id
            self.save_selection()
            self.add_recent_folder(target.cwd)
            return {
                'ok': True,
                'agent': target.id,
                'agent_name': target.name,
                'cwd': target.cwd,
                'sessionId': target.session_id,
                'session_status': target.session_status,
                'supports_continue': target.supports_continue,
                'is_new': True
            }

    async def set_cwd(self, new_cwd, session_mode="new"):
        if self.manager_lock.locked():
            return {'ok': False, 'error': 'Сервер занят переключением конфигурации'}

        async with self.manager_lock:
            cur = self.get_active()
            res = await cur.set_cwd(new_cwd, session_mode=session_mode)
            if res.get('ok'):
                self.add_recent_folder(cur.cwd)
                self.save_selection()
                res['session_status'] = cur.session_status
                res['agent'] = cur.id
                res['agent_name'] = cur.name
                res['supports_continue'] = cur.supports_continue
            return res

    async def take_screenshot(self, region=False, output=None, scale=None):
        RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
        uid = os.urandom(4).hex()
        filename = f'screenshot_{int(time.time()*1000)}_{uid}.jpg'
        shot_path = RUNTIME / filename
        cmd = ['grim', '-t', 'jpeg', '-q', '80']
        if scale is not None:
            try:
                cmd.extend(['-s', str(float(scale))])
            except (TypeError, ValueError):
                pass
        if region:
            slurp_res = await asyncio.create_subprocess_exec('slurp', stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            slurp_out, _ = await slurp_res.communicate()
            if slurp_res.returncode != 0 or not slurp_out.strip():
                return {'ok': False, 'error': 'Выделение области отменено'}
            cmd.extend(['-g', slurp_out.decode().strip()])
        elif output:
            cmd.extend(['-o', str(output)])
        cmd.append(str(shot_path))
        proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        _, err = await proc.communicate()
        if proc.returncode != 0:
            return {'ok': False, 'error': f'Ошибка создания снимка экрана: {err.decode().strip()}'}
        if not shot_path.exists() or shot_path.stat().st_size == 0:
            return {'ok': False, 'error': 'Файл снимка экрана пуст или не был создан'}
        return {
            'ok': True,
            'path': str(shot_path),
            'size': shot_path.stat().st_size,
            'filename': filename
        }

    async def paste_clipboard_image(self):
        """Read image (or copied image file URI) from Wayland clipboard into RUNTIME."""
        from urllib.parse import unquote, urlparse
        proc = await asyncio.create_subprocess_exec(
            'wl-paste', '--list-types',
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        out, _ = await proc.communicate()
        if proc.returncode != 0 or not out:
            return {'ok': True, 'has_image': False}

        types_list = [t.strip() for t in out.decode('utf-8', errors='ignore').splitlines() if t.strip()]
        preferred = ('image/png', 'image/jpeg', 'image/jpg', 'image/webp', 'image/bmp', 'image/tiff')
        chosen_mime = next((m for m in preferred if m in types_list), None)
        if not chosen_mime:
            chosen_mime = next((m for m in types_list if m.startswith('image/')), None)

        RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
        uid = os.urandom(4).hex()

        if chosen_mime:
            p_data = await asyncio.create_subprocess_exec(
                'wl-paste', '--no-newline', '--type', chosen_mime,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            raw, err = await p_data.communicate()
            if p_data.returncode != 0 or not raw:
                return {'ok': False, 'has_image': False, 'error': f'Не удалось прочитать изображение из буфера: {err.decode().strip()}'}
            try:
                from PIL import Image
                import io
                with Image.open(io.BytesIO(raw)) as im:
                    im.load()
                    fmt = (im.format or '').lower()
                    if fmt in ('png', 'jpeg', 'jpg', 'webp'):
                        ext = 'jpg' if fmt in ('jpeg', 'jpg') else fmt
                        out_path = RUNTIME / f'paste_{int(time.time()*1000)}_{uid}.{ext}'
                        out_path.write_bytes(raw)
                    else:
                        out_path = RUNTIME / f'paste_{int(time.time()*1000)}_{uid}.png'
                        im.convert('RGBA').save(out_path, format='PNG')
                return {'ok': True, 'has_image': True, 'path': str(out_path), 'size': out_path.stat().st_size}
            except Exception as exc:
                return {'ok': False, 'has_image': False, 'error': f'Повреждённое изображение в буфере: {exc}'}

        if 'text/uri-list' in types_list:
            p_uri = await asyncio.create_subprocess_exec(
                'wl-paste', '--no-newline', '--type', 'text/uri-list',
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            raw_uri, _ = await p_uri.communicate()
            if p_uri.returncode == 0 and raw_uri:
                for line in raw_uri.decode('utf-8', errors='ignore').splitlines():
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    parsed = urlparse(line)
                    if parsed.scheme == 'file':
                        cand = pathlib.Path(unquote(parsed.path))
                        if cand.is_file() and cand.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp'):
                            out_path = RUNTIME / f'paste_{int(time.time()*1000)}_{uid}{cand.suffix.lower()}'
                            out_path.write_bytes(cand.read_bytes())
                            return {'ok': True, 'has_image': True, 'path': str(out_path), 'size': out_path.stat().st_size}
        return {'ok': True, 'has_image': False}

    async def get_selection_context(self):
        """Grab primary Wayland selection (wl-paste -p) and focused non-chibi Hyprland window."""
        selection = ''
        try:
            p_sel = await asyncio.create_subprocess_exec(
                'wl-paste', '-p', '--no-newline',
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            raw_sel, _ = await asyncio.wait_for(p_sel.communicate(), timeout=2)
            if p_sel.returncode == 0 and raw_sel:
                selection = raw_sel.decode('utf-8', errors='replace').strip()
                if len(selection) > 8000:
                    selection = selection[:8000] + '\n…(обрезано)'
        except Exception:
            pass

        win_class = ''
        win_title = ''
        try:
            p_aw = await asyncio.create_subprocess_exec(
                'hyprctl', 'clients', '-j',
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            raw_cl, _ = await asyncio.wait_for(p_aw.communicate(), timeout=2)
            if p_aw.returncode == 0 and raw_cl:
                clients = json.loads(raw_cl.decode('utf-8', errors='ignore'))
                non_pet = [
                    c for c in clients
                    if isinstance(c, dict)
                    and 'chibi-pet' not in str(c.get('class', '')).lower()
                    and 'chibi-pet' not in str(c.get('title', '')).lower()
                ]
                non_pet.sort(key=lambda c: int(c.get('focusHistoryID', 9999)))
                if non_pet:
                    top = non_pet[0]
                    win_class = str(top.get('class') or '').strip()
                    win_title = str(top.get('title') or '').strip()
        except Exception:
            pass

        return {
            'ok': True,
            'selection': selection,
            'window_class': win_class,
            'window_title': win_title,
        }

    @staticmethod
    def format_attached_files(file_paths):
        """Read text/code/log/PDF attachments into prompt context blocks."""
        if not file_paths or not isinstance(file_paths, list):
            return ''
        blocks = []
        for raw_p in file_paths[:5]:
            p = pathlib.Path(str(raw_p))
            if not p.is_file():
                continue
            name = p.name
            ext = p.suffix.lower()
            content = ''
            try:
                if ext == '.pdf':
                    res = subprocess.run(
                        ['pdftotext', str(p), '-'],
                        capture_output=True, text=True, timeout=8
                    )
                    if res.returncode == 0 and res.stdout.strip():
                        content = res.stdout.strip()
                    else:
                        from pypdf import PdfReader
                        reader = PdfReader(str(p))
                        content = '\n'.join((pg.extract_text() or '') for pg in reader.pages[:25]).strip()
                else:
                    if p.stat().st_size > 2 * 1024 * 1024:
                        content = p.read_bytes()[:262144].decode('utf-8', errors='replace') + '\n…(файл > 2MB, показан фрагмент)'
                    else:
                        raw_bytes = p.read_bytes()
                        if b'\x00' in raw_bytes[:4096]:
                            blocks.append(f'[Прикреплённый бинарный файл: {name} ({p}), {len(raw_bytes)} байт]')
                            continue
                        content = raw_bytes.decode('utf-8', errors='replace')
            except Exception as exc:
                blocks.append(f'[Не удалось прочитать файл {name}: {exc}]')
                continue

            if len(content) > 24000:
                content = content[:24000] + '\n…(обрезано до 24000 символов)'
            blocks.append(f'[Прикреплённый файл: {name} ({p})]\n```\n{content}\n```')
        return '\n\n'.join(blocks)


def parse_zen_tabs(include_blank=False):
    zen_dir = pathlib.Path(os.path.expanduser('~/.config/zen'))
    if not zen_dir.is_dir():
        return {'ok': False, 'error': 'Каталог ~/.config/zen не найден'}

    profiles_ini = zen_dir / 'profiles.ini'
    profile_path = None
    if profiles_ini.is_file():
        cp = configparser.ConfigParser()
        try:
            cp.read(profiles_ini)
            for sec in cp.sections():
                if sec.startswith('Install') and cp.has_option(sec, 'Default'):
                    cand = zen_dir / cp.get(sec, 'Default')
                    if cand.is_dir():
                        profile_path = cand
                        break
            if not profile_path:
                for sec in cp.sections():
                    if sec.startswith('Profile') and cp.get(sec, 'Default', fallback='0') == '1':
                        rel = cp.get(sec, 'IsRelative', fallback='1') == '1'
                        p = cp.get(sec, 'Path', fallback='')
                        cand = (zen_dir / p) if rel else pathlib.Path(p)
                        if cand.is_dir():
                            profile_path = cand
                            break
        except Exception:
            pass

    if not profile_path or not profile_path.is_dir():
        candidates = list(zen_dir.glob('*Default*')) + list(zen_dir.glob('*.default*'))
        if candidates:
            profile_path = candidates[0]

    if not profile_path or not profile_path.is_dir():
        return {'ok': False, 'error': 'Профиль Zen не найден'}

    session_files = [
        profile_path / 'sessionstore-backups' / 'recovery.jsonlz4',
        profile_path / 'sessionstore.jsonlz4',
        profile_path / 'sessionstore-backups' / 'recovery.baklz4',
        profile_path / 'sessionstore-backups' / 'previous.jsonlz4',
    ]
    target_file = None
    for c in session_files:
        if c.is_file() and c.stat().st_size > 0:
            target_file = c
            break

    if not target_file:
        return {'ok': False, 'error': f'Файлы сессии не найдены в профиле {profile_path.name}'}

    try:
        raw = target_file.read_bytes()
        if len(raw) < 12 or raw[:8] != b'mozLz40\x00':
            return {'ok': False, 'error': 'Некорректный формат файла сессии mozLz4'}
        uncompressed_size = int.from_bytes(raw[8:12], 'little')
        if uncompressed_size <= 0 or uncompressed_size > 60 * 1024 * 1024:
            return {'ok': False, 'error': f'Недопустимый размер распаковки: {uncompressed_size}'}

        lib = ctypes.cdll.LoadLibrary('liblz4.so')
        dst = ctypes.create_string_buffer(uncompressed_size)
        res = lib.LZ4_decompress_safe(raw[12:], dst, len(raw) - 12, uncompressed_size)
        if res != uncompressed_size:
            return {'ok': False, 'error': 'Ошибка декомпрессии LZ4'}

        data = json.loads(dst.raw.decode('utf-8', errors='replace'))
    except Exception as e:
        return {'ok': False, 'error': f'Ошибка чтения снимка сессии: {e}'}

    mtime = target_file.stat().st_mtime
    dt = datetime.datetime.fromtimestamp(mtime)
    snapshot_time_str = dt.strftime('%d.%m.%Y %H:%M:%S')
    snapshot_short_str = dt.strftime('%d.%m %H:%M')

    tabs_list = []
    tab_id_counter = 1
    for w_idx, win in enumerate(data.get('windows', [])):
        selected_idx = win.get('selected', 1) - 1
        for t_idx, tab in enumerate(win.get('tabs', [])):
            entries = tab.get('entries', [])
            idx = tab.get('index', len(entries)) - 1
            entry = entries[idx] if (0 <= idx < len(entries)) else (entries[-1] if entries else {})
            url = entry.get('url', '').strip()
            title = entry.get('title', '').strip() or url
            if not include_blank and (not url or url.startswith('about:')):
                continue
            tabs_list.append({
                'id': f'zen_tab_{tab_id_counter}',
                'window': w_idx,
                'tab_index': t_idx,
                'title': title,
                'url': url,
                'pinned': bool(tab.get('pinned', False)),
                'is_active': (t_idx == selected_idx),
                'last_accessed': tab.get('lastAccessed', 0)
            })
            tab_id_counter += 1

    return {
        'ok': True,
        'profile': profile_path.name,
        'source_file': target_file.name,
        'snapshot_time': snapshot_time_str,
        'snapshot_short': snapshot_short_str,
        'count': len(tabs_list),
        'tabs': tabs_list
    }


def _strip_xml_wrappers(text: str) -> str:
    cleaned = re.sub(r'<ADDITIONAL_METADATA>[\s\S]*?</ADDITIONAL_METADATA>', '', text)
    m = re.search(r'<USER_REQUEST>\s*([\s\S]*?)\s*</USER_REQUEST>', cleaned)
    if m:
        cleaned = m.group(1)
    cleaned = re.sub(r'<(?:environment_context|codex_apps_client_time_context|SYSTEM_MESSAGE)>[\s\S]*?</(?:environment_context|codex_apps_client_time_context|SYSTEM_MESSAGE)>', '', cleaned)
    return cleaned.strip()


def _extract_codex_text(content) -> str:
    if isinstance(content, str):
        return _strip_xml_wrappers(content)
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get('text'):
                parts.append(str(item['text']))
        return _strip_xml_wrappers('\n'.join(parts))
    return ''


def list_resumable_chats(agent_id: str):
    """Return saved chats inside Chibi-Pet AND recent chats from the selected external backend."""
    import sqlite3
    pet_chats = []
    try:
        files = sorted(HISTORY.root.glob('text-*.json'), key=lambda p: p.stat().st_mtime, reverse=True)
        for p in files[:25]:
            turns = HISTORY.read(p.stem, [])
            if not isinstance(turns, list) or not turns:
                continue
            first_u = str(turns[0].get('user', '')).strip().replace('\n', ' ')
            last_u = str(turns[-1].get('user', '')).strip().replace('\n', ' ')
            label = (last_u or first_u or p.stem)[:72]
            is_arch = '-archive-' in p.stem
            parts = p.stem.split('-')
            ag = parts[1] if len(parts) >= 3 else 'pet'
            pet_chats.append({
                'id': p.stem,
                'source': 'pet',
                'agent': ag,
                'title': label,
                'turns': len(turns),
                'archived': is_arch,
                'subtitle': datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime('%m-%d %H:%M'),
            })
    except Exception:
        pass

    backend_chats = []
    if agent_id == 'antigravity':
        db = pathlib.Path.home() / '.gemini' / 'antigravity' / 'conversation_summaries.db'
        if db.is_file():
            try:
                con = sqlite3.connect(f'file:{db}?mode=ro', uri=True, timeout=2)
                rows = con.execute(
                    "SELECT conversation_id, title, preview, step_count, last_modified_time "
                    "FROM conversation_summaries WHERE step_count > 0 "
                    "ORDER BY last_modified_time DESC LIMIT 20"
                ).fetchall()
                con.close()
                for cid, title, preview, steps, lm in rows:
                    label = (str(title or '').strip() or str(preview or '').strip() or str(cid)[:8])
                    backend_chats.append({
                        'id': str(cid),
                        'source': 'backend',
                        'agent': 'antigravity',
                        'title': label[:72],
                        'turns': int(steps or 0),
                        'subtitle': str(lm or '')[:16].replace('T', ' '),
                    })
            except Exception:
                pass
    elif agent_id == 'codex':
        sess_root = pathlib.Path.home() / '.codex' / 'sessions'
        if sess_root.is_dir():
            try:
                jfiles = sorted(sess_root.rglob('*.jsonl'), key=lambda p: p.stat().st_mtime, reverse=True)[:20]
                for jf in jfiles:
                    title = jf.stem
                    turns_cnt = 0
                    try:
                        for raw_line in jf.read_text(errors='ignore').splitlines()[:120]:
                            d = json.loads(raw_line)
                            pl = d.get('payload')
                            if d.get('type') == 'response_item' and isinstance(pl, dict) and pl.get('type') == 'message':
                                role = pl.get('role')
                                txt = _extract_codex_text(pl.get('content'))
                                if role in ('user', 'assistant') and txt:
                                    turns_cnt += 1
                                    if role == 'user' and title == jf.stem:
                                        title = txt.replace('\n', ' ')[:72]
                    except Exception:
                        pass
                    backend_chats.append({
                        'id': str(jf),
                        'source': 'backend',
                        'agent': 'codex',
                        'title': title,
                        'turns': turns_cnt,
                        'subtitle': datetime.datetime.fromtimestamp(jf.stat().st_mtime).strftime('%m-%d %H:%M'),
                    })
            except Exception:
                pass
    elif agent_id == 'claude':
        cl_root = pathlib.Path.home() / '.claude' / 'projects'
        if cl_root.is_dir():
            try:
                jfiles = sorted(cl_root.rglob('*.jsonl'), key=lambda p: p.stat().st_mtime, reverse=True)[:20]
                for jf in jfiles:
                    title = jf.stem
                    turns_cnt = 0
                    try:
                        for raw_line in jf.read_text(errors='ignore').splitlines()[:120]:
                            d = json.loads(raw_line)
                            if d.get('type') in ('user', 'assistant'):
                                msg = d.get('message', {})
                                txt = _extract_codex_text(msg.get('content') if isinstance(msg, dict) else '')
                                if txt:
                                    turns_cnt += 1
                                    if d.get('type') == 'user' and title == jf.stem:
                                        title = txt.replace('\n', ' ')[:72]
                    except Exception:
                        pass
                    backend_chats.append({
                        'id': str(jf),
                        'source': 'backend',
                        'agent': 'claude',
                        'title': title,
                        'turns': turns_cnt,
                        'subtitle': datetime.datetime.fromtimestamp(jf.stat().st_mtime).strftime('%m-%d %H:%M'),
                    })
            except Exception:
                pass

    return {
        'ok': True,
        'agent': agent_id,
        'pet_chats': pet_chats,
        'backend_chats': backend_chats,
    }


def load_resumable_turns(source: str, chat_id: str, agent_id: str):
    """Extract (user, assistant) turns from a saved pet chat or external backend session."""
    if source == 'pet':
        if not re.fullmatch(r'[A-Za-z0-9._-]+', str(chat_id)):
            raise ValueError('Invalid pet chat ID')
        turns = HISTORY.read(chat_id, [])
        if not isinstance(turns, list) or not turns:
            raise ValueError('Pet chat is empty or not found')
        return turns

    if source != 'backend':
        raise ValueError('Unknown chat source')

    turns = []
    if agent_id == 'antigravity':
        if not re.fullmatch(r'[A-Za-z0-9-]+', str(chat_id)):
            raise ValueError('Invalid Antigravity conversation ID')
        transcript = pathlib.Path.home() / '.gemini' / 'antigravity' / 'brain' / chat_id / '.system_generated' / 'logs' / 'transcript.jsonl'
        if transcript.is_file():
            cur_u = ''
            cur_a = []
            for line in transcript.read_text(errors='ignore').splitlines():
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                tp = d.get('type')
                if tp == 'USER_INPUT':
                    if cur_u and cur_a:
                        turns.append({'user': cur_u[:16000], 'assistant': '\n\n'.join(cur_a)[:16000]})
                    cur_u = _strip_xml_wrappers(str(d.get('content') or ''))
                    cur_a = []
                elif tp == 'PLANNER_RESPONSE':
                    c = str(d.get('content') or '').strip()
                    if c:
                        cur_a.append(c)
            if cur_u:
                turns.append({'user': cur_u[:16000], 'assistant': ('\n\n'.join(cur_a) or '(продолжение диалога)')[:16000]})
        if not turns:
            import sqlite3
            db = pathlib.Path.home() / '.gemini' / 'antigravity' / 'conversation_summaries.db'
            if db.is_file():
                con = sqlite3.connect(f'file:{db}?mode=ro', uri=True, timeout=2)
                rows = con.execute(
                    "SELECT user_body, agent_body FROM conversations_fts "
                    "WHERE conversation_id = ? ORDER BY chunk_index ASC LIMIT 20",
                    (chat_id,)
                ).fetchall()
                con.close()
                for ub, ab in rows:
                    u = _strip_xml_wrappers(str(ub or ''))
                    a = str(ab or '').strip()
                    if u or a:
                        turns.append({'user': (u or '(контекст)')[:16000], 'assistant': (a or '...')[:16000]})
    elif agent_id == 'codex':
        p = pathlib.Path(str(chat_id)).resolve()
        sess_root = (pathlib.Path.home() / '.codex' / 'sessions').resolve()
        if not p.is_file() or not p.is_relative_to(sess_root):
            raise ValueError('Codex session file not found')
        cur_u = ''
        cur_a = []
        for line in p.read_text(errors='ignore').splitlines():
            try:
                d = json.loads(line)
            except Exception:
                continue
            pl = d.get('payload')
            if d.get('type') == 'response_item' and isinstance(pl, dict) and pl.get('type') == 'message':
                role = pl.get('role')
                txt = _extract_codex_text(pl.get('content'))
                if not txt:
                    continue
                if role == 'user':
                    if cur_u and cur_a:
                        turns.append({'user': cur_u[:16000], 'assistant': '\n\n'.join(cur_a)[:16000]})
                    cur_u = txt
                    cur_a = []
                elif role == 'assistant':
                    cur_a.append(txt)
        if cur_u:
            turns.append({'user': cur_u[:16000], 'assistant': ('\n\n'.join(cur_a) or '...')[:16000]})
    elif agent_id == 'claude':
        p = pathlib.Path(str(chat_id)).resolve()
        cl_root = (pathlib.Path.home() / '.claude' / 'projects').resolve()
        if not p.is_file() or not p.is_relative_to(cl_root):
            raise ValueError('Claude session file not found')
        cur_u = ''
        cur_a = []
        for line in p.read_text(errors='ignore').splitlines():
            try:
                d = json.loads(line)
            except Exception:
                continue
            if d.get('type') == 'user':
                msg = d.get('message', {})
                txt = _extract_codex_text(msg.get('content') if isinstance(msg, dict) else '')
                if txt:
                    if cur_u and cur_a:
                        turns.append({'user': cur_u[:16000], 'assistant': '\n\n'.join(cur_a)[:16000]})
                    cur_u = txt
                    cur_a = []
            elif d.get('type') == 'assistant':
                msg = d.get('message', {})
                txt = _extract_codex_text(msg.get('content') if isinstance(msg, dict) else '')
                if txt:
                    cur_a.append(txt)
        if cur_u:
            turns.append({'user': cur_u[:16000], 'assistant': ('\n\n'.join(cur_a) or '...')[:16000]})

    if not turns:
        raise ValueError('Selected conversation has no readable text turns')
    return turns[-50:]


manager = AgentManager()


async def handle(reader, writer):
    try:
        raw = await asyncio.wait_for(reader.readline(), 300)
        if not raw:
            return
        req = json.loads(raw)
        action = req.get('action')
        cur_agent = manager.get_active()

        if action == 'settings_status':
            agents = await manager.get_available_agents_info()
            cur_agent = manager.get_active()
            result = {
                'ok': True, 'agent': cur_agent.id, 'default_agent': DEFAULT_AGENT,
                'model_connection': model_chat.configuration(HISTORY), 'agent_models': cur_agent.model_info,
                'available_agents': agents, 'busy': manager.manager_lock.locked() or cur_agent.lock.locked(),
                'pet_settings': read_pet_settings(), 'avatars': AVATARS.catalog(),
            }
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action in ("list_models", "set_model", "check_model"):
            if manager.manager_lock.locked() or cur_agent.lock.locked():
                raise ValueError("Wait for the current request")
            async with manager.manager_lock:
                async with cur_agent.lock:
                    model = req.get("model", "")
                    if cur_agent.id == "direct":
                        cfg = model_chat.draft(HISTORY, req)
                        if action == "list_models":
                            result = {"ok": True, "models": await model_chat.models(cfg)}
                        elif action == "check_model":
                            await model_chat.check(cfg)
                            result = {"ok": True}
                        else:
                            model_chat.save(HISTORY, cfg)
                            await cur_agent.start()
                            result = {"ok": True, "model_connection": model_chat.configuration(HISTORY)}
                    else:
                        if action == "check_model":
                            raise ValueError("Select direct chat to test an API endpoint")
                        await cur_agent.start()
                        if action == "set_model":
                            await cur_agent.choose_model(model)
                            choices = HISTORY.read("agent_models", {})
                            choices[cur_agent.id] = model
                            if not HISTORY.write("agent_models", choices):
                                raise OSError("Could not save model preference")
                        result = {"ok": True, "models": [m["modelId"] for m in cur_agent.model_info.get("availableModels", [])]}
            writer.write((json.dumps(result) + "\n").encode())
            await writer.drain()

        elif action == 'set_pet_settings':
            settings = update_pet_settings(req.get('changes'))
            writer.write((json.dumps({'ok': True, 'pet_settings': settings}) + '\n').encode())
            await writer.drain()

        elif action == 'save_avatar':
            avatar_id = AVATARS.save(req.get('name'), req.get('pixels'))
            settings = update_pet_settings({'avatar': avatar_id})
            result = {'ok': True, 'pet_settings': settings, 'avatars': AVATARS.catalog()}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'delete_avatar':
            avatar_id = req.get('avatar')
            if not isinstance(avatar_id, str) or not AVATARS.exists(avatar_id):
                raise ValueError('This avatar is no longer available')
            settings = read_pet_settings()
            if settings['avatar'] == avatar_id:
                remaining = [a['id'] for a in AVATARS.catalog() if a['id'] != avatar_id]
                if not remaining: raise ValueError('Keep at least one avatar')
                settings = update_pet_settings({'avatar': remaining[0]})
            AVATARS.delete(avatar_id)
            result = {'ok': True, 'pet_settings': settings, 'avatars': AVATARS.catalog()}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'restore_builtin_avatars':
            AVATARS.restore_builtins()
            result = {'ok': True, 'pet_settings': read_pet_settings(), 'avatars': AVATARS.catalog()}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'load_avatar':
            result = {'ok': True, 'drawing': AVATARS.editable(req.get('avatar'))}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'ping':
            agents_info = await manager.get_available_agents_info()
            cur_model = cur_agent.model_info.get('currentModelId') or "не определена"
            result = {
                'ok': True,
                'status': 'ready',
                'connected': cur_agent.session_id is not None,
                'is_generating': cur_agent.is_generating,
                'pending_permission': cur_agent.pending_permission,
                'agent': cur_agent.id,
                'agent_name': cur_agent.name,
                'available_agents': agents_info,
                'cwd': cur_agent.cwd,
                'folder_choices': manager.get_folder_choices(),
                'session_id': cur_agent.session_id,
                'session_status': cur_agent.session_status,
                'supports_continue': cur_agent.supports_continue,
                'model': cur_model,
                'permission_mode': cur_agent.permission_mode
            }
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'set_agent_path':
            agent = req.get('agent')
            async with manager.manager_lock:
                active = manager.get_active()
                if active.is_generating or active.lock.locked():
                    raise ValueError('Wait for the current agent request to finish')
                owner = agent.removesuffix('_cli') if isinstance(agent, str) else ''
                if owner not in manager.adapters or agent not in agent_paths.NAMES:
                    raise ValueError('Unknown agent')
                value = agent_paths.set_path(agent, req.get('path'))
                if owner == manager.active_agent_id and active.proc:
                    await active.stop()
            result = {'ok': True, 'path': value}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'set_agent':
            agent_id = req.get('agent', '')
            session_mode = req.get('session_mode', 'new')
            result = await manager.set_agent(agent_id, session_mode=session_mode)
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'set_cwd':
            cwd = req.get('cwd', '')
            session_mode = req.get('session_mode', 'new')
            result = await manager.set_cwd(cwd, session_mode=session_mode)
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'list_resumable_chats':
            result = list_resumable_chats(cur_agent.id)
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'resume_chat':
            if manager.manager_lock.locked():
                result = {'ok': False, 'error': 'Agent configuration is changing'}
            else:
                source = str(req.get('source', 'pet'))
                chat_id = str(req.get('id', ''))
                async with manager.manager_lock:
                    adapter = manager.get_active()
                    if adapter.is_generating or adapter.lock.locked():
                        result = {'ok': False, 'error': 'Wait for the current reply to finish'}
                    else:
                        turns = load_resumable_turns(source, chat_id, adapter.id)
                        thread = adapter.thread()
                        if source != 'pet' or chat_id != thread:
                            HISTORY.archive(thread)
                            if not HISTORY.write(thread, turns):
                                raise OSError('Unable to save resumed chat')
                        async with adapter.lock:
                            if adapter.proc and adapter.proc.returncode is None and adapter.session_id:
                                await adapter.new_session(adapter.cwd)
                            else:
                                await adapter.start()
                            adapter.restore_context = True
                        last = turns[-1]
                        preview = f"Resumed ({len(turns)} turns)\n\nYou: {str(last.get('user', ''))[:240]}\n\nChibi: {str(last.get('assistant', ''))[:500]}"
                        result = {'ok': True, 'turns_count': len(turns), 'preview_text': preview}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action in ('history', 'new_chat', 'restore_chat'):
            if action != 'history':
                if manager.manager_lock.locked():
                    result = {'ok': False, 'error': 'Agent configuration is changing'}
                else:
                    async with manager.manager_lock:
                        archive_id = req.get('id') if action == 'restore_chat' else None
                        if action == 'restore_chat' and not isinstance(archive_id, str):
                            raise ValueError('Invalid saved chat ID')
                        adapter = manager.get_active()
                        if archive_id and archive_id not in {item['id'] for item in HISTORY.archives(adapter.thread())}:
                            raise ValueError('Saved chat not found')
                        result = await adapter.reset(archive_id)
            else:
                kind = req.get('kind', 'text')
                thread = 'voice' if kind == 'voice' else cur_agent.thread()
                result = {'ok': True, 'turns': HISTORY.read(thread, [])[-16:],
                          'archives': HISTORY.archives(thread) if kind != 'voice' else []}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action in ('web_search', 'github_issues'):
            result = await (web_search(req.get('query', '')) if action == 'web_search'
                            else github_issues(cur_agent.cwd))
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'list_plugins':
            result = {
                'ok': True,
                'agent': cur_agent.id,
                'plugins': plugin_mgr.load_plugins(agent_id=cur_agent.id),
                'n8n': await plugin_mgr.n8n_status(),
            }
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'add_plugin':
            items = plugin_mgr.add_plugin(
                req.get('name', ''),
                req.get('kind', 'n8n_webhook'),
                req.get('target', ''),
                description=req.get('description', ''),
                icon=req.get('icon', ''),
            )
            if req.get('kind') == 'mcp':
                await _refresh_agent_mcp_if_idle(cur_agent)
            result = {'ok': True, 'agent': cur_agent.id, 'plugins': plugin_mgr.load_plugins(agent_id=cur_agent.id), 'n8n': await plugin_mgr.n8n_status()}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'toggle_plugin':
            pid = str(req.get('id', ''))
            items = plugin_mgr.toggle_plugin(pid, agent_id=cur_agent.id)
            if any(p.get('id') == pid and p.get('kind') == 'mcp' for p in items):
                await _refresh_agent_mcp_if_idle(cur_agent)
            result = {'ok': True, 'agent': cur_agent.id, 'plugins': items, 'n8n': await plugin_mgr.n8n_status()}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'delete_plugin':
            pid = str(req.get('id', ''))
            had_mcp = any(p.get('id') == pid and p.get('kind') == 'mcp' for p in plugin_mgr.load_plugins(agent_id=cur_agent.id))
            items = plugin_mgr.delete_plugin(pid)
            if had_mcp:
                await _refresh_agent_mcp_if_idle(cur_agent)
            result = {'ok': True, 'agent': cur_agent.id, 'plugins': plugin_mgr.load_plugins(agent_id=cur_agent.id), 'n8n': await plugin_mgr.n8n_status()}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'list_plugin_actions':
            actions = plugin_mgr.list_actions()
            groups = {}
            for item in actions:
                status = '' if item['configured'] else ' · needs workflow'
                groups.setdefault(item['provider_name'], []).append(
                    f"/plugin {item['id']} — {item['description']}{status}")
            sections = ['**' + name + '**\n' + '\n'.join(lines) for name, lines in groups.items()]
            result = {'ok': True, 'actions': actions,
                      'text': 'Use /plugin info <action> for inputs and connection details.\n\n' + '\n\n'.join(sections)}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'notes_panel':
            notes = HISTORY.read('plugin_notes', {})
            if not isinstance(notes, dict):
                raise ValueError('Notes storage is invalid')
            operation = req.get('operation', 'list')
            if operation == 'save':
                title, content = str(req.get('title', '')).strip(), str(req.get('text', '')).strip()
                if not title or not content or len(title) > 120 or len(content) > 12000:
                    raise ValueError('Enter a title (up to 120 characters) and note (up to 12,000 characters)')
                await plugin_mgr.catalog.run_local('notes.save', {'title': title, 'text': content}, HISTORY, cur_agent.cwd, {})
                notes = HISTORY.read('plugin_notes', {})
            elif operation == 'delete':
                await plugin_mgr.catalog.run_local('notes.delete', {'id': str(req.get('id', ''))}, HISTORY, cur_agent.cwd, {})
                notes = HISTORY.read('plugin_notes', {})
            elif operation != 'list':
                raise ValueError('Unknown notes operation')
            result = {'ok': True, 'notes': [{'id': key, 'title': value.get('title', ''), 'text': value.get('text', '')}
                       for key, value in reversed(list(notes.items())) if isinstance(value, dict)]}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'run_plugin':
            if req.get('from_chat') is True:
                context = req.get('context')
                result = await plugin_mgr.catalog_command(
                    str(req.get('id', '')), str(req.get('text', '')), cur_agent.cwd,
                    context=context if isinstance(context, dict) else None, capture=manager.take_screenshot)
            else:
                result = await plugin_mgr.run_plugin(
                    str(req.get('id', '')), text=str(req.get('text', '')),
                    last_message=str(req.get('last_message', '')), cwd=cur_agent.cwd,
                    agent_id=cur_agent.id)
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'n8n_control':
            st = await plugin_mgr.control_n8n(str(req.get('mode', 'toggle')))
            result = {'ok': True, 'n8n': st}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'get_folders':
            result = {
                'ok': True,
                'cwd': cur_agent.cwd,
                'choices': manager.get_folder_choices()
            }
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'get_zen_tabs':
            include_blank = req.get('include_blank', False)
            result = parse_zen_tabs(include_blank=include_blank)
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'warm_agent':
            if not manager.manager_lock.locked():
                manager.get_active().prewarm()
            writer.write((json.dumps({'ok': True}) + '\n').encode())
            await writer.drain()

        elif action == 'message':
            if manager.manager_lock.locked():
                err = 'Сервер занят переключением агента или папки'
                writer.write((json.dumps({'ok': False, 'error': err, 'event': 'error'}, ensure_ascii=False) + '\n').encode())
                await writer.drain()
                return
            text = req.get('text', '')
            note_request = re.match(r'^\s*(?:запомни|сохрани\s+(?:это\s+)?(?:в\s+)?заметк[уа]|remember(?:\s+this)?|save\s+(?:a\s+)?note)\s*[:：]\s*(.+?)\s*$', str(text), re.IGNORECASE | re.DOTALL)
            if note_request:
                content = note_request.group(1).strip()
                if len(content) > 12000:
                    raise ValueError('Note is too long (maximum 12,000 characters)')
                title = content.split('\n', 1)[0][:80]
                await plugin_mgr.catalog.run_local('notes.save', {'title': title, 'text': content}, HISTORY, cur_agent.cwd, {})
                result = {'ok': True, 'event': 'done', 'result': {'text': 'Сохранила в заметки.' if re.search('[А-Яа-яЁё]', str(text)) else 'Saved to Notes.'}}
                writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
                await writer.drain()
                return
            image_path = req.get('image_path')
            file_paths = req.get('file_paths', [])
            zen_tabs = req.get('zen_tabs', [])
            sel_ctx = req.get('selection_context')

            prefix_blocks = []
            if sel_ctx and isinstance(sel_ctx, dict):
                wc = str(sel_ctx.get('window_class') or '').strip()
                wt = str(sel_ctx.get('window_title') or '').strip()
                sel = str(sel_ctx.get('selection') or '').strip()
                if wc or wt:
                    prefix_blocks.append(f"[Активное окно: {wc} — {wt}]".strip(" —"))
                if sel:
                    prefix_blocks.append(f"[Выделенный текст]:\n{sel}")
            if zen_tabs and isinstance(zen_tabs, list):
                tab_lines = ["[Вкладки браузера Zen, прикреплённые пользователем]:"]
                for i, t in enumerate(zen_tabs, 1):
                    t_title = str(t.get('title', '')).strip()
                    t_url = str(t.get('url', '')).strip()
                    tab_lines.append(f"{i}. {t_title} ({t_url})")
                prefix_blocks.append("\n".join(tab_lines))
            files_block = AgentManager.format_attached_files(file_paths)
            if files_block:
                prefix_blocks.append(files_block)

            if prefix_blocks:
                combined_ctx = "\n\n".join(prefix_blocks)
                text = f"{combined_ctx}\n\n{text}".strip() if text else combined_ctx

            terminal_sent = False

            async def on_event(ev):
                nonlocal terminal_sent
                if writer.is_closing():
                    return
                writer.write((json.dumps(ev, ensure_ascii=False) + '\n').encode())
                await writer.drain()
                terminal_sent = ev.get('event') in ('done', 'cancelled', 'error')

            prompt = asyncio.create_task(cur_agent.prompt(
                text, image_path=image_path, event_callback=on_event))
            disconnected = asyncio.create_task(reader.read(1))
            try:
                done, _ = await asyncio.wait((prompt, disconnected),
                                             return_when=asyncio.FIRST_COMPLETED)
                if prompt in done:
                    result = prompt.result()
                    if not terminal_sent:
                        if not result.get('ok'):
                            result['event'] = 'error'
                        await on_event(result)
                elif not terminal_sent and cur_agent.active_event_callback is on_event:
                    await cur_agent.cancel()
                    try:
                        await asyncio.wait_for(asyncio.shield(prompt), 5)
                    except asyncio.TimeoutError:
                        await cur_agent.stop()
            finally:
                disconnected.cancel()
                if not prompt.done():
                    prompt.cancel()
                await asyncio.gather(prompt, disconnected, return_exceptions=True)

        elif action == 'cancel':
            result = await cur_agent.cancel()
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'permission':
            opt_id = req.get('optionId')
            allow = req.get('allow')
            result = await cur_agent.reply_permission(option_id=opt_id, allow=allow, request_id=req.get('requestId'))
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'take_screenshot':
            region = req.get('region', False)
            output = req.get('output')
            scale = req.get('scale')
            result = await manager.take_screenshot(region=region, output=output, scale=scale)
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'paste_clipboard_image':
            result = await manager.paste_clipboard_image()
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'get_selection_context':
            result = await manager.get_selection_context()
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'delete_attachment':
            path_str = req.get('path', '')
            try:
                p = pathlib.Path(path_str)
                if p.is_file() and p.resolve().is_relative_to(RUNTIME.resolve()):
                    p.unlink(missing_ok=True)
                    result = {'ok': True}
                else:
                    result = {'ok': False, 'error': 'Файл не найден или находится вне каталога сессии'}
            except Exception as e:
                result = {'ok': False, 'error': str(e)}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'status':
            agents_info = await manager.get_available_agents_info()
            cur_model = cur_agent.model_info.get('currentModelId') or "не определена"
            result = {
                'ok': True,
                'is_generating': cur_agent.is_generating,
                'current_response': cur_agent.current_response,
                'current_thought': cur_agent.current_thought,
                'pending_permission': cur_agent.pending_permission,
                'agent': cur_agent.id,
                'agent_name': cur_agent.name,
                'available_agents': agents_info,
                'cwd': cur_agent.cwd,
                'folder_choices': manager.get_folder_choices(),
                'session_id': cur_agent.session_id,
                'session_status': cur_agent.session_status,
                'supports_continue': cur_agent.supports_continue,
                'model': cur_model
            }
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        elif action == 'set_permission_mode':
            mode = normalize_permission_mode(req.get('mode', 'default'))
            if not mode:
                result = {'ok': False, 'error': 'Unknown permission mode'}
            else:
                settings = update_pet_settings({'permission_mode': mode})
                for adapter in manager.adapters.values():
                    adapter.permission_mode = mode
                result = {'ok': True, 'mode': mode, 'pet_settings': settings}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

        else:
            result = {'ok': False, 'error': f'Неизвестное действие: {action}'}
            writer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
            await writer.drain()

    except asyncio.TimeoutError:
        writer.write((json.dumps({'ok': False, 'error': 'Таймаут запроса'}, ensure_ascii=False) + '\n').encode())
        await writer.drain()
    except Exception as e:
        writer.write((json.dumps({'ok': False, 'error': str(e)}, ensure_ascii=False) + '\n').encode())
        await writer.drain()
    finally:
        writer.close()
        with contextlib.suppress(OSError):
            await writer.wait_closed()


async def serve():
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(RUNTIME, 0o700)
    if SOCKET.exists():
        try:
            r, w = await asyncio.open_unix_connection(str(SOCKET))
            w.close()
            await w.wait_closed()
            print('Broker already running', file=sys.stderr)
            return
        except (ConnectionRefusedError, FileNotFoundError):
            SOCKET.unlink(missing_ok=True)

    server = await asyncio.start_unix_server(handle, path=str(SOCKET), limit=1048576)
    os.chmod(SOCKET, 0o600)
    if not HISTORY.path('pet_settings').exists():
        HISTORY.write('pet_settings', PET_SETTINGS)
    stop = asyncio.get_running_loop().create_future()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.cancel)

    try:
        async with server:
            with contextlib.suppress(asyncio.CancelledError):
                await stop
    finally:
        for adapter in manager.adapters.values():
            if adapter.warm_task and not adapter.warm_task.done():
                adapter.warm_task.cancel()
                await asyncio.gather(adapter.warm_task, return_exceptions=True)
            await adapter.stop()
        SOCKET.unlink(missing_ok=True)


async def call():
    try:
        req = json.loads(sys.stdin.readline() if sys.argv[2] == "-" else sys.argv[2])
        reader, writer = await asyncio.open_unix_connection(str(SOCKET), limit=8 * 1024 * 1024)
        writer.write((json.dumps(req, ensure_ascii=False) + '\n').encode())
        await writer.drain()
        while True:
            line = await asyncio.wait_for(reader.readline(), 360)
            if not line:
                break
            line_str = line.decode().strip()
            if not line_str:
                continue
            print(line_str, flush=True)
            try:
                data = json.loads(line_str)
                if 'event' not in data or data.get('event') in ('done', 'cancelled', 'error'):
                    break
            except Exception:
                pass
        writer.close()
        await writer.wait_closed()
    except (OSError, ValueError, IndexError, asyncio.TimeoutError) as e:
        print(json.dumps({'ok': False, 'error': f'Не удалось связаться с сервисом: {e}'}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    try:
        asyncio.run(call() if len(sys.argv) > 1 and sys.argv[1] == 'call' else serve())
    except KeyboardInterrupt:
        pass
