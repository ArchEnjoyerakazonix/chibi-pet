"""OpenAI Realtime voice, using the same local audio and agent bridge as Chibi."""
import asyncio
import base64
import contextlib
import json
import os
import time
from urllib.parse import urlencode

import websockets
import tools
from voice_settings import read_voice

MODEL = "gpt-realtime"
INSTRUCTIONS = (
    "Ты голосовой собеседник чиби на рабочем столе. Следуй предпочтениям пользователя о языке и длине ответа. "
    "Задачи, требующие файлов, кода или инструментов, передавай через ask_agent. "
    "Если требуется разрешение, попроси пользователя посмотреть запрос в интерфейсе. "
    "Не утверждай, что задача выполнена, пока агент не сообщил результат."
)


def pcm_16_to_24(data):
    """Resample 16 kHz signed PCM to 24 kHz, preserving a continuous frame duration."""
    from array import array
    samples = array("h")
    samples.frombytes(data)
    out = array("h")
    for i in range(0, len(samples) - 1, 2):
        a, b = samples[i], samples[i + 1]
        out.extend((a, (a + b) // 2, b))
    return out.tobytes()


class Session:
    def __init__(self, socket, companion):
        self.socket = socket
        self.companion = companion
        self.response_active = False
        self.pending_results = []
        self.tasks = set()
        self.item_id = None
        self.item_started = 0.0
        self.output_samples = 0
        self.heard = ""
        self.said = ""

    async def send(self, event):
        await self.socket.send(json.dumps(event, ensure_ascii=False))

    async def send_realtime_input(self, audio=None, text=None, audio_stream_end=False):
        if audio is not None:
            await self.send({"type": "input_audio_buffer.append",
                             "audio": base64.b64encode(pcm_16_to_24(audio.data)).decode()})
        elif text:
            await self.send({"type": "conversation.item.create", "item": {
                "type": "message", "role": "user",
                "content": [{"type": "input_text", "text": text}]}})
            await self.send({"type": "response.create"})
        # Server VAD receives silence when push-to-talk is released.

    async def interrupt(self):
        companion = self.companion
        async with companion.speaker_lock:
            await companion.speaker.stop()
        companion.speaking = False
        companion.drop_audio = True
        companion.set_state(companion.idle_state())
        if self.item_id:
            played_ms = max(0, min(int((time.monotonic() - self.item_started) * 1000),
                                   self.output_samples * 1000 // 24000))
            await self.send({"type": "conversation.item.truncate", "item_id": self.item_id,
                             "content_index": 0, "audio_end_ms": played_ms})
            self.item_id = None

    async def call_agent(self, call_id, arguments):
        try:
            try:
                args = json.loads(arguments)
                result = await tools.run("ask_agent", args)
            except (ValueError, TypeError):
                result = "Не удалось разобрать запрос к агенту."
            await self.send({"type": "conversation.item.create", "item": {
                "type": "function_call_output", "call_id": call_id, "output": result}})
            if self.response_active:
                self.pending_results.append(call_id)
            else:
                await self.send({"type": "response.create"})
        finally:
            task = asyncio.current_task()
            active = any(item is not task and not item.done() for item in self.tasks)
            from voice import emit
            emit("agent_work", active=active)

    async def receive(self):
        from voice import emit, HISTORY
        async for raw in self.socket:
            event = json.loads(raw)
            kind = event.get("type", "")
            c = self.companion
            if kind == "error":
                error = event.get("error") or {}
                code = error.get("code", "")
                # A VAD cancellation may race with the locally requested stop.
                if code not in ("response_cancel_not_active",):
                    raise RuntimeError(error.get("message", "Realtime error"))
            elif kind == "response.created":
                self.response_active = True
                c.drop_audio = False
                self.said = ""
            elif kind == "input_audio_buffer.speech_started":
                if c.speaking or c.speaker.busy or self.item_id:
                    await self.interrupt()
                    emit("interrupted")
            elif kind == "response.output_audio.delta":
                if c.drop_audio or (c.ptt and c.talking):
                    continue
                item_id = event.get("item_id")
                if item_id != self.item_id:
                    self.item_id = item_id
                    self.item_started = time.monotonic()
                    self.output_samples = 0
                audio = base64.b64decode(event["delta"])
                self.output_samples += len(audio) // 2
                c.speaking = True
                c.set_state("speaking")
                async with c.speaker_lock:
                    await c.speaker.write(audio)
            elif kind == "conversation.item.input_audio_transcription.completed":
                self.heard = event.get("transcript", "")
                emit("heard", text=self.heard, final=True)
            elif kind == "response.output_audio_transcript.delta":
                self.said += event.get("delta", "")
                emit("said", text=self.said, final=False)
            elif kind == "response.output_audio_transcript.done":
                self.said = event.get("transcript", self.said)
                emit("said", text=self.said, final=True)
            elif kind == "response.function_call_arguments.done" and event.get("name") == "ask_agent":
                emit("agent_work", active=True)
                task = asyncio.create_task(self.call_agent(event["call_id"], event.get("arguments", "{}")))
                self.tasks.add(task)
                task.add_done_callback(self.tasks.discard)
            elif kind == "response.done":
                self.response_active = False
                c.speaking = False
                c.drop_audio = False
                c.set_state(c.idle_state())
                if (self.heard or self.said) and not os.environ.get("COMPANION_FAKE_MIC"):
                    HISTORY.append("voice", self.heard, self.said)
                self.heard = ""
                if self.pending_results:
                    self.pending_results.clear()
                    await self.send({"type": "response.create"})

    async def close(self):
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)


async def run(companion, key, voice, url=None, model=None):
    from voice import emit
    custom = url is not None
    if not key and not custom:
        emit("error", message="OpenAI API key missing. Add OPENAI_API_KEY to ~/.config/quasar-companion/env.")
        return
    model = model or MODEL
    url = (url or "wss://api.openai.com/v1/realtime") + "?" + urlencode({"model": model})
    retries = 0
    while not companion.stopping:
        try:
            async with websockets.connect(
                url, additional_headers={"Authorization": "Bearer " + key} if key else {},
                max_size=8 * 1024 * 1024, open_timeout=15,
            ) as socket:
                session = Session(socket, companion)
                companion.session = session
                await session.send({"type": "session.update", "session": {
                    "type": "realtime", "instructions": INSTRUCTIONS + "\nUser preferences:\n" + __import__("prompt_profile").render(),
                    "output_modalities": ["audio"],
                    "audio": {
                        "input": {"format": {"type": "audio/pcm", "rate": 24000},
                                  "transcription": {"model": "gpt-4o-mini-transcribe"},
                                  "turn_detection": {"type": "server_vad", "silence_duration_ms": 700,
                                                     "interrupt_response": True}},
                        "output": {"format": {"type": "audio/pcm", "rate": 24000}, "voice": voice},
                    },
                    "tools": [{"type": "function", "name": "ask_agent",
                               "description": "Delegate tasks requiring files, code or tools to the desktop agent.",
                               "parameters": {"type": "object", "properties": {
                                   "prompt": {"type": "string"}}, "required": ["prompt"]}}],
                    "tool_choice": "auto",
                }})
                companion.state = ""
                companion.set_state(companion.idle_state())
                emit("ready", model=model, voice=voice, provider="custom" if custom else "openai")
                started = time.monotonic()
                microphone = asyncio.create_task(companion.pump_microphone(session))
                replies = asyncio.create_task(session.receive())
                stop = asyncio.create_task(companion.stop_signal.wait())
                try:
                    done, _ = await asyncio.wait((microphone, replies, stop), return_when=asyncio.FIRST_COMPLETED)
                    if microphone in done:
                        microphone.result()
                        raise OSError("Microphone stream ended")
                    if replies in done:
                        replies.result()
                finally:
                    for task in (microphone, replies, stop):
                        task.cancel()
                    await asyncio.gather(microphone, replies, stop, return_exceptions=True)
                    await session.close()
                    companion.session = None
                    await companion.speaker.stop()
                if companion.stopping:
                    return
                if time.monotonic() - started >= 30:
                    retries = 0
                raise OSError("Realtime connection closed")
        except asyncio.CancelledError:
            raise
        except Exception as error:
            companion.session = None
            companion.speaking = False
            await companion.speaker.stop()
            status = getattr(getattr(error, "response", None), "status_code", None)
            if status in (401, 403):
                emit("error", message="OpenAI API rejected the key or access to Realtime.")
                return
            retries += 1
            if retries >= 5:
                emit("error", message="OpenAI Realtime connection failed: " + str(error)[:250])
                return
            emit("reconnecting", reason="OpenAI Realtime connection interrupted", attempt=retries)
            await asyncio.sleep(min(2 ** (retries - 1), 8))
