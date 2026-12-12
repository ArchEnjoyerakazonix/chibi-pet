#!/usr/bin/env python3
"""One-shot speech synthesis and playback for Chibi-Pet text replies."""
import asyncio
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import tempfile

env = pathlib.Path.home() / ".config/quasar-companion/env"
for line in (env.read_text().splitlines() if env.is_file() else []):
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

VOICE_DIR = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(VOICE_DIR))
from voice_settings import VOICES, read_voice  # noqa: E402

MALE_GEMINI_VOICES = {
    "Achird", "Algenib", "Algieba", "Alnilam", "Charon", "Enceladus",
    "Fenrir", "Iapetus", "Orus", "Puck", "Rasalgethi", "Sadachbia",
    "Sadaltager", "Schedar", "Umbriel", "Zubenelgenubi",
}
SELECTION_FILE = pathlib.Path(
    os.environ.get("XDG_STATE_HOME", str(pathlib.Path.home() / ".local/state"))
) / "chibi-pet" / "selection.json"


def emit(event: str, **fields) -> None:
    print(json.dumps({"event": event, **fields}, ensure_ascii=False), flush=True)


def active_backend() -> str | None:
    try:
        data = json.loads(SELECTION_FILE.read_text())
        if isinstance(data, dict) and isinstance(data.get("selected_backend"), str):
            return data["selected_backend"]
    except (OSError, ValueError):
        pass
    return None


def resolve_gemini_voice() -> str:
    backend = active_backend()
    if backend:
        try:
            v = read_voice(backend)
            if v in VOICES:
                return v
        except ValueError:
            pass
    v = read_voice()
    return v if v in VOICES else "Kore"


def markdown_to_speech(text: str, limit: int = 2400) -> str:
    """Convert markdown response into clean natural spoken text."""
    # Replace multi-line fenced code blocks so TTS does not read raw syntax aloud.
    cleaned = re.sub(r"```[^\n]*\n[\s\S]*?```", "\nкод.\n", text or "")
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\((?:https?://|file://)[^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"^\s{0,3}#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"^\s{0,3}>\s?", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"^\s*[-*+]\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"^\s*\d+\.\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = cleaned.replace("**", "").replace("__", "").replace("~~", "")
    cleaned = re.sub(r"(?<!\w)\*([^\*\n]+)\*(?!\w)", r"\1", cleaned)
    cleaned = re.sub(r"\n{2,}", "\n", cleaned).strip()
    if len(cleaned) > limit:
        cut = cleaned[:limit].rsplit(" ", 1)[0].rstrip(".,;:")
        cleaned = (cut or cleaned[:limit]) + "…"
    return cleaned


def synthesize_gemini(text: str, voice_name: str, out_path: pathlib.Path) -> bool:
    if not os.environ.get("GEMINI_API_KEY"):
        return False
    from google import genai
    from google.genai import types

    client = genai.Client()
    resp = client.models.generate_content(
        model="gemini-3.8-flash-lite-tts",
        contents=text,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                )
            ),
        ),
    )
    cand = (resp.candidates or [None])[0]
    parts = getattr(getattr(cand, "content", None), "parts", None) or []
    for part in parts:
        inline = getattr(part, "inline_data", None)
        if inline and inline.data:
            out_path.write_bytes(inline.data)
            return True
    return False


async def synthesize_edge_tts(text: str, gemini_voice: str, out_path: pathlib.Path) -> bool:
    has_cyr = bool(re.search(r"[а-яА-ЯёЁ]", text))
    if has_cyr:
        edge_voice = "ru-RU-DmitryNeural" if gemini_voice in MALE_GEMINI_VOICES else "ru-RU-SvetlanaNeural"
    else:
        edge_voice = "en-US-AndrewMultilingualNeural" if gemini_voice in MALE_GEMINI_VOICES else "en-US-AvaMultilingualNeural"
    edge_bin = str(pathlib.Path.home() / ".local/bin/edge-tts")
    if not pathlib.Path(edge_bin).is_file():
        edge_bin = "edge-tts"
    proc = await asyncio.create_subprocess_exec(
        edge_bin, "--voice", edge_voice, "--text", text, "--write-media", str(out_path),
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
    )
    code = await proc.wait()
    return code == 0 and out_path.is_file() and out_path.stat().st_size > 0


async def main() -> int:
    raw_line = sys.stdin.readline()
    if not raw_line:
        emit("error", message="No input text")
        return 1
    try:
        payload = json.loads(raw_line)
        raw_text = str(payload.get("text", ""))
    except ValueError:
        raw_text = raw_line

    spoken = markdown_to_speech(raw_text)
    if not spoken:
        emit("error", message="Nothing to speak")
        return 1

    voice_name = resolve_gemini_voice()
    player_proc = None
    tmp_files: list[pathlib.Path] = []
    loop = asyncio.get_running_loop()

    def terminate_child():
        if player_proc and player_proc.returncode is None:
            try:
                player_proc.kill()
            except ProcessLookupError:
                pass

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, terminate_child)

    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            wav_path = pathlib.Path(tf.name)
        tmp_files.append(wav_path)

        use_mp3 = False
        ok = False
        try:
            ok = await asyncio.to_thread(synthesize_gemini, spoken, voice_name, wav_path)
        except Exception:
            ok = False

        play_path = wav_path
        if not ok:
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tf2:
                mp3_path = pathlib.Path(tf2.name)
            tmp_files.append(mp3_path)
            if await synthesize_edge_tts(spoken, voice_name, mp3_path):
                ok = True
                use_mp3 = True
                play_path = mp3_path

        if not ok:
            emit("error", message="TTS synthesis failed")
            return 1

        play_env = dict(os.environ)
        play_env["PIPEWIRE_PROPS"] = "{ application.name = quasar-companion }"
        emit("speaking", active=True, voice=voice_name)

        if use_mp3:
            cmd = ["mpv", "--no-video", "--really-quiet", "--no-terminal", str(play_path)]
        else:
            cmd = ["pw-play", str(play_path)]

        player_proc = await asyncio.create_subprocess_exec(
            *cmd, env=play_env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        await player_proc.wait()
        emit("speaking", active=False)
        return 0
    finally:
        for p in tmp_files:
            try:
                p.unlink(missing_ok=True)
            except OSError:
                pass


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
