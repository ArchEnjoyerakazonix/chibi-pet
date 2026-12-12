import asyncio
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'voice' / 'voice.py'
spec = importlib.util.spec_from_file_location('companion_voice', path)
voice = importlib.util.module_from_spec(spec)
spec.loader.exec_module(voice)


class AudioClockTests(unittest.IsolatedAsyncioTestCase):
    async def run_chunks(self, *, ptt=False, talking=False, muted=False):
        companion = voice.Companion()
        companion.ptt, companion.talking, companion.muted = ptt, talking, muted
        async def chunks():
            yield bytes(voice.CHUNK)
            yield bytes(voice.CHUNK)
        companion.microphone_chunks = chunks
        class Session:
            def __init__(self): self.frames = []
            async def send_realtime_input(self, *, audio): self.frames.append(audio.data)
        session = Session()
        await companion.pump_microphone(session)
        return session.frames

    async def test_silence_advances_live_clock(self):
        self.assertEqual(await self.run_chunks(), [bytes(voice.CHUNK)] * 2)

    async def test_released_push_to_talk_sends_silence(self):
        self.assertEqual(await self.run_chunks(ptt=True), [bytes(voice.CHUNK)] * 2)

    async def test_mute_sends_no_audio(self):
        for ptt in (False, True):
            self.assertEqual(await self.run_chunks(ptt=ptt, muted=True), [])

    async def test_clean_speech_interrupts_playback(self):
        from unittest.mock import AsyncMock
        import array

        companion = voice.Companion()
        companion.ptt = False
        companion.echo_route = object()
        companion.speaking = True
        companion.speaker.stop = AsyncMock()
        samples = array.array("h", [2000] * (voice.CHUNK // 2)).tobytes()

        async def chunks():
            yield bytes(voice.CHUNK)
            yield samples
            yield samples

        companion.microphone_chunks = chunks
        session = AsyncMock()
        await companion.pump_microphone(session)
        companion.speaker.stop.assert_awaited_once()
        self.assertTrue(companion.drop_audio)
        self.assertFalse(companion.speaking)
        self.assertTrue(any(call.kwargs["audio"].data != bytes(voice.CHUNK)
                            for call in session.send_realtime_input.await_args_list))

if __name__ == '__main__':
    unittest.main()
