"""Read-only services invoked from the pet's tool menu."""
import asyncio
import json
import os
from pathlib import Path
from urllib.parse import urlencode


async def github_issues(cwd):
    process = await asyncio.create_subprocess_exec(
        "gh", "issue", "list", "--limit", "10", "--json", "number,title,url",
        cwd=cwd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        output, error = await asyncio.wait_for(process.communicate(), 20)
        if process.returncode:
            raise RuntimeError(error.decode(errors="replace").strip())
        issues = json.loads(output)
        return {"ok": True, "text": "\n\n".join(
            f"#{item['number']} {item['title']}\n{item['url']}" for item in issues
        ) or "No open issues in this project."}
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


def gemini_key():
    if key := os.environ.get("GEMINI_API_KEY"):
        return key
    try:
        lines = (Path.home() / ".config/quasar-companion/env").read_text().splitlines()
    except OSError:
        return None
    for line in lines:
        name, _, value = line.partition("=")
        if name.strip() == "GEMINI_API_KEY":
            return value.strip()
    return None


async def web_search(query):
    if not isinstance(query, str) or not query.strip() or len(query) > 4000:
        raise ValueError("Enter a search query of up to 4,000 characters")
    url = "https://www.google.com/search?" + urlencode({"q": query})
    try:
        return await grounded_search(query)
    except Exception as exc:
        messages = {429: "Search quota reached", 503: "Search service busy",
                    401: "Search credentials rejected", 403: "Search access denied"}
        message = messages.get(getattr(exc, "code", None), "Search unavailable")
        return {"ok": True, "text": message, "browser_url": url}


async def grounded_search(query):
    from google import genai
    from google.genai import types

    if not (key := gemini_key()):
        raise RuntimeError("Gemini API key missing")
    async with genai.Client(api_key=key).aio as client:
        result = await asyncio.wait_for(client.models.generate_content(
            model="gemini-3.1-flash-lite",
            contents="Search the public web for the following query and summarize the results.\n" + query,
            config=types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())]),
        ), timeout=35)
    if not result.candidates:
        raise RuntimeError("Search returned no results")
    metadata = result.candidates[0].grounding_metadata
    chunks = metadata.grounding_chunks if metadata else []
    sources = [{"title": item.web.title, "url": item.web.uri}
               for item in chunks or [] if item.web and item.web.uri]
    if not sources:
        raise RuntimeError("Web search did not return verifiable sources")
    return {"ok": True, "text": result.text or "", "sources": sources[:10]}
