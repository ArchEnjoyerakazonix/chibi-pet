import asyncio
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "voice"))
import openai_voice
import websockets


class CustomRealtimeTest(unittest.IsolatedAsyncioTestCase):
    async def test_local_endpoint_receives_model_voice_and_auth(self):
        observed = asyncio.Future()
        async def handler(ws):
            event = json.loads(await ws.recv())
            observed.set_result((ws.request.path, ws.request.headers.get("Authorization"), event))
            await ws.wait_closed()

        class Speaker:
            async def stop(self): pass
        class Companion:
            stopping = False
            speaker = Speaker()
            stop_signal = asyncio.Event()
            def set_state(self, state): pass
            def idle_state(self): return "idle"
            async def pump_microphone(self, session): await asyncio.Future()

        async with websockets.serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            companion = Companion()
            task = asyncio.create_task(openai_voice.run(companion, "sample", "my-voice", f"ws://127.0.0.1:{port}/realtime", "my model"))
            try:
                path, auth, event = await asyncio.wait_for(observed, 10)
                self.assertEqual(path, "/realtime?model=my+model")
                self.assertEqual(auth, "Bearer sample")
                self.assertEqual(event["session"]["audio"]["output"]["voice"], "my-voice")
            finally:
                companion.stopping = True
                companion.stop_signal.set()
                await asyncio.wait_for(task, 5)
