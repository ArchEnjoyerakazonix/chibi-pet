"""Built-in actions invoked by the chat's explicit plugin commands."""
import asyncio
import os
from pathlib import Path
import stat
import subprocess

from integrations import web_search

TEXT_TYPES = {".txt", ".md", ".rst", ".log", ".csv", ".tsv", ".json", ".toml", ".yaml", ".yml"}
READ_LIMIT = 12000
BUILTIN_ACTIONS = {
    "files.find": "Find filenames in the current workspace",
    "files.read": "Read a workspace text file or the first five pages of a PDF",
    "browser.search": "Search the public web",
    "telegram.draft": "Fill the chat input with a Telegram reply drafting prompt",
}


def _workspace(cwd):
    if not cwd:
        raise ValueError("Choose a workspace folder first")
    path = Path(cwd).resolve(strict=True)
    if not path.is_dir():
        raise ValueError("Choose a workspace folder first")
    return path


def _find_files(workspace, query):
    matches = []
    visited = 0
    for folder, dirs, names in os.walk(workspace, followlinks=False):
        dirs[:] = sorted(name for name in dirs if not name.startswith(".") and name not in {"node_modules", "__pycache__"})
        visited += 1 + len(names)
        for name in sorted(names):
            path = Path(folder) / name
            if not name.startswith(".") and query.casefold() in name.casefold() and not path.is_symlink():
                matches.append(str(path.relative_to(workspace)))
                if len(matches) == 25:
                    return "\n".join(matches) + "\n\nShowing the first 25 matches."
        if visited >= 20000:
            return "\n".join(matches + ["Search stopped after scanning 20,000 entries. Try a smaller workspace."])
    return "\n".join(matches) or "No matching filenames in this workspace."


def _read_file(workspace, argument):
    relative = Path(argument)
    if relative.is_absolute() or any(part.startswith(".") for part in relative.parts):
        raise ValueError("Enter a visible file path relative to the workspace")
    path = (workspace / relative).resolve(strict=True)
    if not path.is_relative_to(workspace) or any(part.startswith(".") for part in path.relative_to(workspace).parts):
        raise ValueError("The file must be visible and inside the workspace")
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Choose a regular file")
    suffix = path.suffix.lower()
    with path.open("rb") as source:
        if suffix == ".pdf":
            if info.st_size > 20 * 1024 * 1024:
                raise ValueError("Choose a PDF smaller than 20 MiB")
            try:
                result = subprocess.run(["pdftotext", "-f", "1", "-l", "5", "-", "-"],
                                        stdin=source, capture_output=True, timeout=8)
            except FileNotFoundError as exc:
                raise ValueError("PDF reading requires pdftotext") from exc
            except subprocess.TimeoutExpired as exc:
                raise ValueError("PDF reading timed out") from exc
            if result.returncode:
                raise ValueError("Could not extract text from this PDF")
            data = result.stdout
        elif suffix in TEXT_TYPES or not suffix:
            data = source.read(READ_LIMIT + 1)
        else:
            raise ValueError("Choose a text file or PDF")
    try:
        content = data[:READ_LIMIT].decode("utf-8", errors="strict" if len(data) <= READ_LIMIT else "ignore")
    except UnicodeDecodeError as exc:
        raise ValueError("This file is not UTF-8 text") from exc
    if "\0" in content:
        raise ValueError("This file is not plain text")
    if not content.strip():
        return "No readable text found."
    return content + ("\n\n[Preview truncated]" if len(data) > READ_LIMIT else "")


async def run_builtin(action, argument, cwd):
    argument = argument.strip()
    if not argument:
        raise ValueError(f"Usage: /plugin {action} <input>")
    if action == "browser.search":
        result = await web_search(argument)
        if result.get("browser_url"):
            result["open_url"] = result["browser_url"]
        if result.get("sources"):
            result["text"] += "\n\n" + "\n".join(s["url"] for s in result["sources"])
        return result
    if action == "telegram.draft":
        return {"ok": True, "fill_prompt": "Draft a Telegram reply based on the context below. Return a draft in the language of the conversation.\n\n" + argument}
    workspace = _workspace(cwd)
    handler = _find_files if action == "files.find" else _read_file
    return {"ok": True, "text": await asyncio.to_thread(handler, workspace, argument)}
