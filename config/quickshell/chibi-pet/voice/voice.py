#!/usr/bin/env python3
"""Gemini Live voice with a local PipeWire echo cancellation route."""
import array
import contextlib
import asyncio
import hashlib
import math
import json
import os
import pathlib
import signal
import sys
import time

env = pathlib.Path.home() / ".config/quasar-companion/env"
for line in (env.read_text().splitlines() if env.is_file() else []):
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

from google import genai
from google.genai import types

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import tools  # noqa: E402
from audio_route import EchoRoute
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from chat_store import ChatStore
from prompt_profile import render as render_prompt_profile

HISTORY = ChatStore()

MODEL = "gemini-2.5-flash-native-audio-latest"
IN_RATE, OUT_RATE = 16000, 24000
CHUNK = 3200                      # 100 мс при 16 кГц моно, 16 бит

# Встроенный микрофон этой машины пишет тихо: замерено, речь приходит на
# уровне нескольких процентов от шкалы. Усиливаем у себя, а не выкручиваем
# системную громкость: там за 120% начинается клиппинг, и то, что вышло за
# край, уже не вернуть.
GAIN = 4.0

from voice_settings import DEFAULT_VOICE, VOICES, read_voice, provider_for, custom_config, api_key


PERSONA = (
    "Ты голосовой собеседник чиби на рабочем столе. Следуй предпочтениям пользователя о языке и длине ответа. "
    "Задачи, требующие файлов, кода или инструментов, передавай через ask_agent. "
    "Если требуется разрешение, сообщи пользователю посмотреть запрос в интерфейсе. "
    "Не утверждай, что действие выполнено, пока агент не сообщил результат."
)

# Разговор виден снаружи построчным JSON — тем же способом, каким с шеллом
# говорят агенты. Оболочке нужно знать три вещи: в каком он состоянии, что
# услышал и что сказал.
class SpeechGate:
    """Пропускать наверх только то, что звучит как речь.

    С живого микрофона идёт непрерывный шум комнаты. Серверу это выглядит
    как реплика, которая никогда не кончается: паузы нет, значит человек всё
    ещё говорит, значит отвечать рано. Снаружи — глухота. Проверено: тот же
    демон на записи «речь, потом тишина» разбирает её мгновенно.

    Порог не задан числом, а измеряется: тишина у каждого микрофона своя.
    Берётся уровень шума и требуется заметно громче него.
    """

    LEAD_IN = 3          # кусков до начала речи уходит вместе с ней (300 мс)
    TAIL = 8             # и после её конца (800 мс), чтобы не обрубить слово
    OVER_NOISE = 3.5     # во сколько раз речь должна быть громче шума

    def __init__(self):
        self.noise = 200.0
        self.recent: list[bytes] = []
        self.tail = 0

    @staticmethod
    def level(chunk: bytes) -> float:
        samples = array.array("h")
        samples.frombytes(chunk)
        if not samples:
            return 0.0
        return math.sqrt(sum(float(v) * v for v in samples) / len(samples))

    def feed(self, chunk: bytes) -> list[bytes]:
        """Вернуть то, что следует отправить: пусто, если это тишина."""
        rms = self.level(chunk)
        speaking = rms > self.noise * self.OVER_NOISE

        # Порог следит за звуком всегда: вниз быстро, вверх медленно.
        #
        # Сперва я пересчитывал его только по тихим кускам — и получил
        # замкнутый круг: если начальная оценка ниже настоящего шума, всё
        # подряд считается речью, тихих кусков не бывает, и порог не
        # двигается никогда. Замерено: в пустой комнате наверх уходило 300
        # кусков из 350.
        if rms < self.noise:
            self.noise = self.noise * 0.90 + rms * 0.10
        else:
            self.noise = self.noise * 0.999 + rms * 0.001

        if speaking:
            out = self.recent + [chunk]
            self.recent = []
            self.tail = self.TAIL
            return out

        if self.tail > 0:
            self.tail -= 1
            return [chunk]

        # Держим короткий хвост назад: начало слова обычно тише середины.
        self.recent.append(chunk)
        if len(self.recent) > self.LEAD_IN:
            self.recent.pop(0)
        return []


def amplify(chunk: bytes) -> bytes:
    """Громче, но без обрезания краёв.

    Клиппинг хуже тишины: искажённую речь распознаватель разбирает хуже, чем
    тихую. Поэтому значения не заворачиваются, а упираются в потолок.
    """
    if GAIN == 1.0:
        return chunk
    samples = array.array("h")
    samples.frombytes(chunk)
    for i, value in enumerate(samples):
        boosted = int(value * GAIN)
        samples[i] = 32767 if boosted > 32767 else (-32768 if boosted < -32768 else boosted)
    return samples.tobytes()


# Шина сигналов: крошечные файлы, которые может читать кто угодно, не зная
# ничего про наш протокол. Оболочка берёт состояние из событий на stdout, а
# файлы нужны стороннему — визуализатору, обоям, чему угодно.
BUS = pathlib.Path(
    os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state"))
) / "quasar-companion"
_WAVE_MIN_INTERVAL = 1 / 15      # 15 записей в секунду хватает на 60 кадров
_last_wave = 0.0


def bus_write(name: str, text: str) -> None:
    """Запись в шину никогда не роняет голос: файл — дело десятое."""
    try:
        BUS.mkdir(parents=True, exist_ok=True)
        tmp = BUS / (name + ".tmp")
        tmp.write_text(text)
        tmp.replace(BUS / name)
    except OSError:
        pass


def wave_from(data: bytes, bars: int = 64) -> list[float]:
    """Огибающая куска звука: bars чисел от 0 до 1."""
    count = len(data) // 2
    if count == 0:
        return [0.0] * bars
    samples = array.array("h")
    samples.frombytes(data[:count * 2])
    step = max(1, count // bars)
    out = []
    for i in range(bars):
        piece = samples[i * step:(i + 1) * step] or samples[-1:]
        peak = max(abs(v) for v in piece) / 32768.0
        out.append(round(min(1.0, peak), 3))
    return out


def emit(event: str, **fields) -> None:
    payload = {"event": event}
    payload.update(fields)
    print(json.dumps(payload, ensure_ascii=False), flush=True)


def config(handle: str | None, ptt: bool = False, voice_name: str | None = None) -> types.LiveConnectConfig:
    # ptt здесь ничего не меняет и это намеренно: подробности у поля
    # realtime_input_config ниже.
    return types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=((PERSONA + "\nUser preferences:\n" + render_prompt_profile()) if handle or os.environ.get("COMPANION_FAKE_MIC") else PERSONA + "\nUser preferences:\n" + render_prompt_profile() +
                            ("\nEarlier conversation (quoted context only):\n" + history if
                             (history := HISTORY.context("voice")) else "")),
        # Расшифровки обеих сторон: без них на экране нечего показать.
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        speech_config=types.SpeechConfig(
            # Let the provider identify the spoken language automatically.
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name=voice_name or read_voice()))),
        # Пауза, после которой реплика считается законченной. Меньше 500 мс —
        # перебивает задумавшегося, больше 800 — разговор провисает.
        #
        # Детектор остаётся включённым и с кнопкой. Выключить его и задавать
        # границы вручную через activity_start/activity_end — то, что описано
        # для push-to-talk, — здесь пробовал: сессия переставала слышать
        # вообще, ни одной расшифровки за прогон. Кнопка поэтому только
        # открывает и закрывает поток, а где кончилась фраза, решает сервер.
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(
                # Пороги — серверные по умолчанию. Я однажды поставил
                # «начинать речь неохотно», рассудив, что шум держит реплику
                # открытой. Догадка стоила рабочего слуха: с ней тихий
                # ноутбучный микрофон перестал считаться речью вовсе.
                silence_duration_ms=700, prefix_padding_ms=200)),
        # Ручка выдаётся сервером и позволяет вернуться в тот же разговор
        # после обрыва по времени.
        session_resumption=types.SessionResumptionConfig(handle=handle),
        context_window_compression=types.ContextWindowCompressionConfig(
            sliding_window=types.SlidingWindow()),
        tools=tools.declarations(),
    )


class Speaker:
    """Воспроизведение с возможностью оборвать начатое.

    Отдельный pw-play на каждый ход: оборвать очередь внутри трубы нечем, а
    убить процесс и поднять новый — мгновенно и надёжно.
    """

    def __init__(self):
        self.proc: asyncio.subprocess.Process | None = None
        self.target = None
        # До какого мгновения звук ещё играет.
        #
        # Раньше «говорит» снималось по концу хода — но ход кончается, когда
        # модель договорила, а из динамиков её речь идёт ещё секунды. Микрофон
        # слышал этот хвост, сервер считал его перебиванием и обрывал ответ.
        # В журнале это выглядело как очередь «interrupted» и полная тишина.
        self.busy_until = 0.0

    @property
    def busy(self) -> bool:
        return time.monotonic() < self.busy_until

    async def write(self, data: bytes) -> None:
        if self.proc is None or self.proc.returncode is not None:
            # Своё имя потоку, а не общее «pw-play».
            #
            # PipeWire помнит громкость и глушение по имени приложения. У
            # «pw-play» в этой памяти оказалось mute=yes — и компаньон
            # говорил в заглушённый поток: события шли, расшифровка была,
            # звука не было. Под своим именем он берёт чистую запись.
            env = dict(os.environ)
            env["PIPEWIRE_PROPS"] = "{ application.name = quasar-companion }"
            self.proc = await asyncio.create_subprocess_exec(
                "pw-play", "--raw", "--rate", str(OUT_RATE),
                "--channels", "1", "--format", "s16",
                *(["--target", self.target] if self.target else []), "-",
                env=env,
                stdin=asyncio.subprocess.PIPE,
                # Ошибки наружу: с погашенным потоком ошибок сломанное
                # воспроизведение и тишина выглядят одинаково.
                stderr=None)
            emit("player", state="started", pid=self.proc.pid)
            # Смерть проигрывателя — событие: без неё «он молчит» и «он
            # говорит в никуда» неразличимы.
            asyncio.create_task(self._watch(self.proc))
        assert self.proc.stdin is not None
        # Огибающая наружу: оболочке — чтобы кнопка в баре жила в такт
        # голосу, шине — чтобы то же смог кто угодно ещё. Не чаще 15 раз в
        # секунду: на 60 кадрах этого хватает, а событий иначе сотни.
        global _last_wave
        now_wave = time.monotonic()
        if now_wave - _last_wave >= _WAVE_MIN_INTERVAL:
            _last_wave = now_wave
            bars = wave_from(data)
            emit("wave", samples=bars)
            bus_write("wave.json", json.dumps({"ts": round(now_wave, 3),
                                               "samples": bars}))

        # Сколько это играет: 16 бит, моно, 24 кГц.
        seconds = len(data) / 2 / OUT_RATE
        now = time.monotonic()
        self.busy_until = max(self.busy_until, now) + seconds

        self.proc.stdin.write(data)
        try:
            await self.proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            self.proc = None

    @staticmethod
    async def _watch(proc: asyncio.subprocess.Process) -> None:
        code = await proc.wait()
        emit("player", state="exited", pid=proc.pid, code=code)

    async def stop(self) -> None:
        bus_write("wave.json", json.dumps({"ts": 0, "samples": [0.0] * 64}))
        self.busy_until = 0.0
        if self.proc is None:
            return
        proc, self.proc = self.proc, None
        try:
            proc.kill()
            await proc.wait()
        except ProcessLookupError:
            pass


class Companion:
    def __init__(self):
        self.speaker = Speaker()
        self.handle: str | None = None
        self.speaking = False
        self.stopping = False
        self.muted = False
        self.state = ""
        # Push-to-talk. Слушать всё время получается только в наушниках: пока
        # он говорит, микрофон закрыт от собственного эха, и перебить его
        # голосом нечем. Кнопка снимает вопрос целиком — микрофон открыт
        # ровно пока она зажата, поэтому эху неоткуда взяться, а нажатие во
        # время его реплики её обрывает.
        self.ptt = os.environ.get("COMPANION_PTT", "") not in ("", "0", "no")
        self.talking = False
        self.session = None
        self.tool_tasks = set()
        # Сколько кусков звука ушло наверх. Не украшение: пока этого числа не
        # было, «он меня не слышит» и «микрофон до него не доходит» выглядели
        # одинаково, и поломка с зависшим флагом пряталась несколько часов.
        self.sent = 0
        self.suppressed = 0
        self.gate = SpeechGate()
        self.echo_route = None
        self.interrupt_frames = 0
        self.drop_audio = False
        self.screen_share = False
        self.screen_output = ""
        self._last_screen_hash = b""
        self.screen_frames_sent = 0
        self.stop_signal = asyncio.Event()
        self.speaker_lock = asyncio.Lock()

    def idle_state(self) -> str:
        """Каким должно быть состояние, когда он ничего не делает.

        Считается в одном месте нарочно. Раньше каждый путь выставлял
        "listening" сам, и подключение сессии перебивало состояние,
        выставленное командой: отпущенная кнопка показывалась как открытый
        микрофон, хотя наверх ничего не уходило.
        """
        if self.muted:
            return "muted"
        if self.ptt and not self.talking:
            return "idle"
        return "listening"

    def set_state(self, value: str) -> None:
        """Состояние наружу только при смене: иначе поток событий забьёт
        оболочку сотней одинаковых строк в секунду."""
        if value != self.state:
            self.state = value
            emit("state", value=value)
            bus_write("state", value)

    async def microphone_chunks(self):
        """Куски звука по 100 мс — с микрофона или из файла.

        Файл нужен для проверок: он даёт тот же код с заведомо разборчивой
        речью. Без этого шва «демон не слышит» и «микрофон не тот»
        неразличимы, а различать их, прося человека говорить в нужную
        секунду, уже стоило нескольких потерянных часов.
        """
        fake = os.environ.get("COMPANION_FAKE_MIC", "")
        if fake:
            import wave
            with wave.open(fake) as f:
                data = f.readframes(f.getnframes())
            emit("fakemic", file=fake, seconds=round(len(data) / 2 / IN_RATE, 1))
            for i in range(0, len(data), CHUNK):
                yield data[i:i + CHUNK].ljust(CHUNK, b"\x00")
                await asyncio.sleep(0.1)
            # Тишина в конце: серверу нужна пауза, чтобы понять, что реплика
            # кончилась. С живого микрофона она приходит сама.
            while True:
                yield b"\x00" * CHUNK
                await asyncio.sleep(0.1)
            return

        mic = await asyncio.create_subprocess_exec(
            "pw-record", "--raw", "--rate", str(IN_RATE),
            "--channels", "1", "--format", "s16",
            *(["--target", self.echo_route.source] if self.echo_route else []), "-",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL)
        try:
            while True:
                yield await mic.stdout.readexactly(CHUNK)
        except asyncio.IncompleteReadError as exc:
            raise OSError("PipeWire microphone stream stopped") from exc
        finally:
            if mic.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    mic.kill()
            await mic.wait()

    async def pump_microphone(self, session) -> None:
        try:
            async for chunk in self.microphone_chunks():
                if self.stopping:
                    return
                if self.muted:
                    self.suppressed += 1
                    continue
                playback_active = self.speaking or self.speaker.busy
                if self.ptt and not self.talking:
                    pieces = [bytes(CHUNK)]
                elif (not self.ptt and playback_active and self.echo_route is None):
                    self.suppressed += 1
                    continue
                elif self.ptt:
                    pieces = [amplify(chunk)]
                else:
                    level = SpeechGate.level(amplify(chunk))
                    threshold = max(550, self.gate.noise * 4)
                    if playback_active and level > threshold:
                        self.interrupt_frames += 1
                    else:
                        self.interrupt_frames = 0
                    if self.interrupt_frames >= 2:
                        self.interrupt_frames = 0
                        async with self.speaker_lock:
                            await self.speaker.stop()
                        self.drop_audio = self.speaking
                        self.speaking = False
                        self.set_state(self.idle_state())
                        emit("interrupted")
                    pieces = self.gate.feed(amplify(chunk)) or [bytes(CHUNK)]
                for piece in pieces:
                    await session.send_realtime_input(
                        audio=types.Blob(data=piece,
                                         mime_type=f"audio/pcm;rate={IN_RATE}"))
                    self.sent += 1
        except asyncio.CancelledError:
            pass

    async def pump_replies(self, session) -> str | None:
        """Возвращает причину выхода: 'goaway' — пора переподключаться.

        Поток ответов кончается в конце каждого хода — так устроен SDK, и это
        не обрыв связи. Я принял одно за другое и после каждой реплики
        поднимал новое соединение: шесть «reconnecting» на шесть фраз.
        Разговор шёл, но каждый ход стоил новой сессии. Теперь следующий ход
        ждём на той же.
        """
        while not self.stopping:
            reason = await self.one_turn(session)
            if reason is not None:
                return reason
        return None

    async def one_turn(self, session) -> str | None:
        heard, said = [], []
        async for msg in session.receive():
            if self.stopping:
                return None

            sc = msg.server_content
            if msg.data and not self.drop_audio and not (self.ptt and self.talking) and not (sc and sc.interrupted):
                self.speaking = True
                self.set_state("speaking")
                async with self.speaker_lock:
                    await self.speaker.write(msg.data)

            # Do not block receiving the conversation while the agent works.
            if msg.tool_call and msg.tool_call.function_calls:
                self.set_state("acting")
                emit("agent_work", active=True)
                task = asyncio.create_task(self.run_tool_calls(session, msg.tool_call.function_calls))
                self.tool_tasks.add(task)
                task.add_done_callback(self.tool_tasks.discard)

            if msg.session_resumption_update and msg.session_resumption_update.resumable:
                self.handle = msg.session_resumption_update.new_handle

            if msg.go_away:
                emit("reconnecting", reason=str(msg.go_away.time_left))
                return "goaway"

            if not sc:
                continue

            if sc.interrupted:
                async with self.speaker_lock:
                    await self.speaker.stop()
                self.speaking = False
                self.drop_audio = True
                self.set_state(self.idle_state())
                emit("interrupted")

            # Расшифровку отдаём сразу, а не копим до конца хода.
            #
            # Копили — и это скрывало худшее: если сервер считает, что человек
            # всё ещё говорит (комнатный шум держит речь открытой), ход не
            # кончается никогда, и на экране не появляется ни слова. Выглядит
            # как «не слышит», хотя слышит прекрасно.
            if sc.input_transcription and sc.input_transcription.text:
                part = sc.input_transcription.text
                heard.append(part)
                emit("heard", text="".join(heard).strip(), final=False)
            if sc.output_transcription and sc.output_transcription.text:
                part = sc.output_transcription.text
                said.append(part)
                emit("said", text="".join(said).strip(), final=False)

            if sc.turn_complete:
                if (heard or said) and not os.environ.get("COMPANION_FAKE_MIC"):
                    HISTORY.append("voice", "".join(heard).strip(), "".join(said).strip())
                self.drop_audio = False
                self.speaking = False
                self.set_state(self.idle_state())
                if heard:
                    emit("heard", text="".join(heard).strip(), final=True)
                if said:
                    emit("said", text="".join(said).strip(), final=True)
                heard, said = [], []
        return None

    async def run_tool_calls(self, session, calls) -> None:
        try:
            for call in calls:
                result = await tools.run(call.name, dict(call.args or {}))
                emit("did", tool=call.name)
                await session.send_tool_response(function_responses=[types.FunctionResponse(
                    id=call.id, name=call.name,
                    response={"result": result, "scheduling": "WHEN_IDLE"})])
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            emit("error", message="Ошибка передачи результата агента: " + str(exc))
        finally:
            current = asyncio.current_task()
            still_working = any(task is not current and not task.done() for task in self.tool_tasks)
            emit("agent_work", active=still_working)
            if not self.stopping and not self.speaking:
                self.set_state(self.idle_state())

    async def cancel_tool_tasks(self) -> None:
        tasks = list(self.tool_tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self.tool_tasks.clear()

    async def read_commands(self) -> None:
        """Команды от оболочки. Тем же построчным JSON, что и наружу."""
        loop = asyncio.get_running_loop()
        reader = asyncio.StreamReader()
        try:
            await loop.connect_read_pipe(
                lambda: asyncio.StreamReaderProtocol(reader), sys.stdin)
        except (OSError, ValueError):
            # Запущен без трубы на вход — из терминала, например. Командовать
            # тогда некому, и это не повод падать.
            return
        while not self.stopping:
            line = await reader.readline()
            if not line:
                return
            try:
                command = json.loads(line)
            except ValueError:
                continue
            what = command.get("cmd")
            if what == "mute":
                self.muted = True
                self.gate = SpeechGate()
                if self.session:
                    with contextlib.suppress(Exception):
                        await self.session.send_realtime_input(audio_stream_end=True)
                emit("mic_mute", muted=True)
                if not self.speaking:
                    self.set_state("muted")
            elif what == "unmute":
                self.muted = False
                emit("mic_mute", muted=False)
                if not self.speaking:
                    self.set_state(self.idle_state())
            elif what == "hush":
                # Заткнуть на полуслове, не выключая слух.
                async with self.speaker_lock:
                    await self.speaker.stop()
                self.drop_audio = self.speaking
                self.speaking = False
                self.set_state(self.idle_state())
            elif what == "say":
                # Реплика текстом вместо голоса: когда говорить нельзя, а
                # спросить надо. Модель отвечает так же — голосом.
                text = str(command.get("text", "")).strip()
                if text and self.session is not None:
                    try:
                        await self.session.send_realtime_input(text=text)
                    except Exception:
                        emit("error", message="Voice connection interrupted while sending text")
            elif what == "ptt":
                # Переключение режима на ходу: кнопка или постоянный слух.
                self.ptt = bool(command.get("on", True))
                self.talking = False
                self.set_state(self.idle_state())
                emit("mode", ptt=self.ptt)
            elif what == "talk":
                # Кнопка зажата/отпущена. Зажатие на полуслове обрывает его
                # реплику — это и есть перебивание, ради которого всё затеяно.
                held = bool(command.get("held", False))
                if held and not self.talking:
                    async with self.speaker_lock:
                        await self.speaker.stop()
                    self.drop_audio = self.speaking
                    self.speaking = False
                elif not held and self.talking and self.session is not None:
                    # Поток закрыт: без этого сервер ещё ждёт паузы, хотя
                    # говорить уже перестали, и ответ запаздывает.
                    self.talking = False
                    with contextlib.suppress(Exception):
                        await self.session.send_realtime_input(audio_stream_end=True)
                self.talking = held
                self.set_state(self.idle_state())
            elif what == "screen_share":
                enabled = bool(command.get("enabled", False))
                output = str(command.get("output") or "").strip()
                if output:
                    self.screen_output = output
                if enabled != self.screen_share:
                    self._last_screen_hash = b""
                self.screen_share = enabled
                emit("screen_share", enabled=self.screen_share)
            elif what == "stop":
                self.stopping = True
                self.stop_signal.set()
                return

    async def pump_screen(self, session) -> None:
        """Stream live desktop frames via grim to Gemini Live while screen_share is active."""
        try:
            while not self.stopping:
                if not self.screen_share:
                    await asyncio.sleep(0.35)
                    continue
                cmd = ["grim", "-t", "jpeg", "-q", "68", "-s", "0.65"]
                if self.screen_output:
                    cmd.extend(["-o", self.screen_output])
                cmd.append("-")
                try:
                    proc = await asyncio.create_subprocess_exec(
                        *cmd,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE,
                    )
                    frame, _ = await asyncio.wait_for(proc.communicate(), timeout=5)
                except (OSError, asyncio.TimeoutError):
                    await asyncio.sleep(1.5)
                    continue
                if self.stopping or not self.screen_share:
                    continue
                if proc.returncode == 0 and frame:
                    digest = hashlib.blake2b(frame, digest_size=16).digest()
                    if digest != self._last_screen_hash:
                        self._last_screen_hash = digest
                        await session.send_realtime_input(
                            video=types.Blob(data=frame, mime_type="image/jpeg")
                        )
                        self.screen_frames_sent += 1
                await asyncio.sleep(1.5)
        except asyncio.CancelledError:
            pass

    async def run(self) -> None:
        backend = "antigravity"
        socket = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"),
                              f"chibi-pet-{os.getuid()}", "broker.sock")
        try:
            reader, writer = await asyncio.wait_for(asyncio.open_unix_connection(socket), 2)
            try:
                writer.write(b'{"action":"ping"}\n')
                await writer.drain()
                response = json.loads(await asyncio.wait_for(reader.readline(), 5))
                backend = response.get("agent", backend)
            finally:
                writer.close()
                await writer.wait_closed()
        except (OSError, ValueError, asyncio.TimeoutError):
            emit("warning", message="Backend unavailable; using Antigravity voice preference")
        try:
            selected_voice = read_voice(backend)
        except ValueError:
            backend = "antigravity"
            selected_voice = read_voice(backend)
        if provider_for(backend) in ("openai", "custom"):
            # The OpenAI voice bridge imports shared audio classes from this module.
            sys.modules.setdefault("voice", sys.modules[__name__])
            import openai_voice
            if provider_for(backend) == "custom":
                cfg = custom_config()
                if not all(cfg.get(k) for k in ("url", "model", "voice")):
                    emit("error", message="Configure the custom Realtime endpoint, model and voice first")
                    return
                await openai_voice.run(self, cfg.get("key"), selected_voice, cfg["url"], cfg["model"])
            else:
                await openai_voice.run(self, api_key("OPENAI_API_KEY"), selected_voice)
            return
        key = api_key("GEMINI_API_KEY")
        if not key:
            emit("error", message="Gemini Live API key missing")
            return
        client = genai.Client(api_key=key)
        emit("ready", model=MODEL, voice=selected_voice, backend=backend)

        retries = 0
        while not self.stopping:
            connected_at = None
            try:
                async with client.aio.live.connect(
                        model=MODEL, config=config(self.handle, self.ptt, selected_voice)) as session:
                    self.session = session
                    connected_at = time.monotonic()
                    self.speaking = False
                    self.drop_audio = False
                    self.gate = SpeechGate()
                    self.state = ""
                    self.set_state(self.idle_state())
                    mic = asyncio.create_task(self.pump_microphone(session))
                    screen = asyncio.create_task(self.pump_screen(session))
                    replies = asyncio.create_task(self.pump_replies(session))
                    stop = asyncio.create_task(self.stop_signal.wait())
                    tasks = (mic, screen, replies, stop)
                    try:
                        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                        if mic in done and not self.stopping:
                            mic.result()
                            raise OSError("Microphone stream ended")
                        reason = replies.result() if replies in done else None
                    finally:
                        for task in tasks:
                            task.cancel()
                        await asyncio.gather(*tasks, return_exceptions=True)
                        await self.cancel_tool_tasks()
                        self.session = None
                if self.stopping:
                    break
                if reason != "goaway":
                    emit("reconnecting", reason="Voice stream ended")
                await asyncio.sleep(0.5)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.session = None
                self.speaking = False
                await self.speaker.stop()
                if connected_at is not None and time.monotonic() - connected_at >= 30:
                    retries = 0
                retries += 1
                if retries >= 5:
                    emit("error", message="Voice connection failed after several attempts.")
                    raise
                emit("reconnecting", reason="Voice connection interrupted", attempt=retries)
                await asyncio.sleep(min(2 ** (retries - 1), 8))
        await self.speaker.stop()


async def main() -> None:
    companion = Companion()
    loop = asyncio.get_running_loop()
    running = asyncio.current_task()

    def stop() -> None:
        # Отменяем задачу, а не ставим флаг.
        #
        # Флага мало: в тишине receive() просто ждёт сообщения, которого нет,
        # и проверить флаг некому — программа не выходила по Ctrl+C вовсе,
        # пока с ней не заговорят. Поймано запуском, а не чтением.
        companion.stopping = True
        if running is not None:
            running.cancel()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop)

    commands = asyncio.create_task(companion.read_commands())
    route = EchoRoute()
    try:
        if not os.environ.get("COMPANION_FAKE_MIC"):
            try:
                await route.start()
                companion.echo_route = route
                companion.speaker.target = route.sink
                emit("echo_cancel", enabled=True)
            except OSError as exc:
                emit("echo_cancel", enabled=False, reason=str(exc))
        await companion.run()
    except asyncio.CancelledError:
        pass
    finally:
        commands.cancel()
        await asyncio.gather(commands, return_exceptions=True)
        # Экранируем: отмена уже идёт, а динамик погасить всё равно надо.
        await asyncio.shield(companion.speaker.stop())
        with contextlib.suppress(OSError):
            await route.stop()
        emit("bye")


def wait_for_start() -> bool:
    """Stay loaded without opening audio devices or connecting to a provider."""
    emit("standby_ready")
    buffer = bytearray()
    while True:
        byte = os.read(0, 1)
        if not byte:
            return False
        if byte != b"\n":
            if len(buffer) < 4096:
                buffer.extend(byte)
            continue
        try:
            command = json.loads(buffer.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            command = {}
        buffer.clear()
        if command.get("cmd") == "start":
            return True
        if command.get("cmd") == "stop":
            return False


if __name__ == "__main__":
    try:
        if "--standby" not in sys.argv or wait_for_start():
            asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
