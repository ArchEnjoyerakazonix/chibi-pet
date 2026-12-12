"""Text chat over an OpenAI-compatible HTTP API with optional MCP tool-loop."""
from contextlib import AsyncExitStack
from urllib.parse import urlsplit
from hashlib import sha256
import json
import os

from prompt_profile import render

PROVIDERS = {
    "ollama": ("http://127.0.0.1:11434/v1", ""),
    "lmstudio": ("http://127.0.0.1:1234/v1", ""),
    "deepseek": ("https://api.deepseek.com", "deepseek-flash"),
}


def endpoint(value):
    if not isinstance(value, str):
        raise ValueError("Enter an HTTP or HTTPS API base URL")
    value = value.strip().rstrip("/")
    u = urlsplit(value)
    if (u.scheme not in ("http", "https") or not u.hostname or u.username is not None
            or u.password is not None or u.query or u.fragment or any(c.isspace() for c in value)):
        raise ValueError("Use a base URL without credentials, query or fragment")
    _ = u.port  # Reject invalid ports before saving.
    return value


def profile(store, url=None):
    saved = store.read("model_connection", {})
    legacy = saved.get("provider", "ollama")
    default = PROVIDERS.get(legacy, PROVIDERS["ollama"])[0]
    url = endpoint(saved.get("url", default) if url is None else url)
    provider = next((key for key, (base, _) in PROVIDERS.items() if base == url), "custom")
    fallback = saved.get("models", {}).get(provider, PROVIDERS.get(provider, ("", ""))[1])
    item = saved.get("profiles", {}).get(url, {})
    return {"url": url, "provider": provider, "model": item.get("model", fallback),
            "key": item.get("key", "")}


def configuration(store):
    cfg = profile(store)
    return {k: v for k, v in cfg.items() if k != "key"} | {"has_key": bool(cfg["key"]), "environment_key": bool(not cfg["key"] and headers(cfg))}


def history_id(cfg):
    if cfg["provider"] != "custom":
        return cfg["provider"]
    return "endpoint-" + sha256(cfg["url"].encode()).hexdigest()[:24]


def draft(store, req):
    url = req.get("url")
    if url is None and req.get("provider") in PROVIDERS:
        url = PROVIDERS[req["provider"]][0]
    cfg = profile(store, url)
    model = req.get("model", cfg["model"])
    key = req.get("key", cfg["key"])
    if not isinstance(model, str) or len(model) > 256:
        raise ValueError("Invalid model ID")
    if not isinstance(key, str) or len(key) > 8192 or "\r" in key or "\n" in key:
        raise ValueError("Invalid API key")
    return cfg | {"model": model.strip(), "key": key.strip()}


def save(store, cfg):
    if not cfg["model"]:
        raise ValueError("Enter a model ID")
    saved = store.read("model_connection", {})
    saved["url"] = cfg["url"]
    saved.setdefault("profiles", {})[cfg["url"]] = {"model": cfg["model"], "key": cfg["key"]}
    if not store.write("model_connection", saved):
        raise OSError("Could not save connection")


def headers(cfg):
    key = cfg["key"]
    if not key and cfg["url"] == "https://api.deepseek.com":
        key = os.environ.get("DEEPSEEK_API_KEY", "")
    return {"Authorization": "Bearer " + key} if key else {}


async def models(cfg):
    import aiohttp
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as client:
        async with client.get(cfg["url"] + "/models", headers=headers(cfg), allow_redirects=False) as response:
            if response.status != 200:
                raise ValueError(f"Model list: HTTP {response.status}")
            return [m["id"] for m in (await response.json())["data"] if isinstance(m.get("id"), str)]


async def check(cfg):
    import aiohttp
    if not cfg["model"]:
        raise ValueError("Select a model to test")
    body = {"model": cfg["model"], "messages": [{"role": "user", "content": "Reply OK"}], "stream": False}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as client:
        async with client.post(cfg["url"] + "/chat/completions", json=body, headers=headers(cfg), allow_redirects=False) as response:
            if response.status != 200:
                raise ValueError(f"Test request: HTTP {response.status}")
            choices = (await response.json()).get("choices")
            if not choices or not isinstance(choices[0].get("message", {}).get("content"), str):
                raise ValueError("Unexpected chat response")


async def _open_mcp_tools(stack, mcp_servers):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    tool_defs = []
    tool_routes = {}
    for srv in mcp_servers or []:
        cmd = srv.get("command")
        if not cmd:
            continue
        env = dict(os.environ)
        for item in srv.get("env") or []:
            if isinstance(item, dict) and item.get("name"):
                env[str(item["name"])] = str(item.get("value", ""))
        params = StdioServerParameters(
            command=str(cmd),
            args=[str(a) for a in (srv.get("args") or [])],
            env=env,
        )
        try:
            read_stream, write_stream = await stack.enter_async_context(stdio_client(params))
            session = await stack.enter_async_context(ClientSession(read_stream, write_stream))
            await session.initialize()
            listed = await session.list_tools()
            for tool in listed.tools:
                if tool.name in tool_routes:
                    continue
                schema = tool.inputSchema if isinstance(tool.inputSchema, dict) else {"type": "object", "properties": {}}
                tool_defs.append({
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": (tool.description or "")[:512],
                        "parameters": schema,
                    },
                })
                tool_routes[tool.name] = session
        except Exception:
            continue
    return tool_defs, tool_routes


def _format_tool_result(result) -> str:
    parts = []
    for block in getattr(result, "content", None) or []:
        btype = getattr(block, "type", "")
        if btype == "text" and getattr(block, "text", None):
            parts.append(block.text)
        elif btype == "image":
            mime = getattr(block, "mimeType", "image/jpeg")
            parts.append(f"[{mime} captured]")
    return "\n".join(parts).strip() or "ok"


async def _stream_round(client, settings, messages, tools, chunk):
    provider = settings["provider"]
    body = {"model": settings["model"], "messages": messages, "stream": True}
    if tools:
        body["tools"] = tools
    async with client.post(
        settings["url"] + "/chat/completions",
        json=body,
        headers=headers(settings),
        allow_redirects=False,
    ) as response:
        if response.status != 200:
            raise ValueError(f"{provider}: HTTP {response.status}. Check the model and credentials.")
        finished = False
        parts = []
        tc_acc = {}
        async for line in response.content:
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                break
            packet = json.loads(data)
            if "error" in packet:
                raise ValueError(f"{provider} interrupted the reply")
            for choice in packet.get("choices", []):
                delta = choice.get("delta") or {}
                piece = delta.get("content")
                if piece:
                    parts.append(piece)
                    await chunk(piece)
                for tc in delta.get("tool_calls") or []:
                    idx = tc.get("index", 0)
                    slot = tc_acc.setdefault(idx, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                    if tc.get("id"):
                        slot["id"] = tc["id"]
                    fn = tc.get("function") or {}
                    if fn.get("name"):
                        slot["function"]["name"] += fn["name"]
                    if fn.get("arguments"):
                        slot["function"]["arguments"] += fn["arguments"]
                finished |= bool(choice.get("finish_reason"))
        tool_calls = [tc_acc[i] for i in sorted(tc_acc)]
        return "".join(parts), tool_calls, finished


async def complete(settings, history, text, chunk, mcp_servers=None, max_tool_rounds=8):
    import aiohttp
    provider = settings["provider"]
    if not settings["model"]:
        raise ValueError("Select an installed model in Backend first")
    messages = [{"role": "system", "content": render()}]
    for turn in history[-12:]:
        messages.extend([{"role": "user", "content": turn["user"]},
                         {"role": "assistant", "content": turn["assistant"]}])
    messages.append({"role": "user", "content": text})
    timeout = aiohttp.ClientTimeout(total=300, sock_connect=8, sock_read=120)

    async with AsyncExitStack() as stack:
        tool_defs, tool_routes = await _open_mcp_tools(stack, mcp_servers) if mcp_servers else ([], {})
        async with aiohttp.ClientSession(timeout=timeout) as client:
            for round_idx in range(max(1, max_tool_rounds)):
                try:
                    content_txt, tool_calls, finished = await _stream_round(
                        client, settings, messages, tool_defs or None, chunk
                    )
                except ValueError as exc:
                    if tool_defs and round_idx == 0 and "HTTP 400" in str(exc):
                        tool_defs = []
                        content_txt, tool_calls, finished = await _stream_round(
                            client, settings, messages, None, chunk
                        )
                    else:
                        raise

                if tool_calls and tool_routes:
                    messages.append({
                        "role": "assistant",
                        "content": content_txt or None,
                        "tool_calls": tool_calls,
                    })
                    for tc in tool_calls:
                        fn_name = (tc.get("function") or {}).get("name", "")
                        raw_args = (tc.get("function") or {}).get("arguments") or "{}"
                        try:
                            args = json.loads(raw_args) if isinstance(raw_args, str) else {}
                        except ValueError:
                            args = {}
                        session = tool_routes.get(fn_name)
                        if session is None:
                            result_txt = f"Unknown tool: {fn_name}"
                        else:
                            try:
                                res = await session.call_tool(fn_name, args if isinstance(args, dict) else {})
                                result_txt = _format_tool_result(res)
                            except Exception as exc:
                                result_txt = f"Tool error: {exc}"
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc.get("id") or fn_name,
                            "content": result_txt,
                        })
                    continue

                if not finished or not content_txt:
                    raise ConnectionError("Incomplete reply. Your previous conversation is saved.")
                return content_txt
            raise RuntimeError(f"{provider}: exceeded max MCP tool rounds ({max_tool_rounds})")
