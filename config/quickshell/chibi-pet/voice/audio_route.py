"""Session-scoped WebRTC echo cancellation on PipeWire."""
import asyncio
import os


class EchoRoute:
    def __init__(self):
        self.source = f"chibi_aec_source_{os.getpid()}"
        self.sink = f"chibi_aec_sink_{os.getpid()}"
        self.module_id = None

    async def pactl(self, *args):
        process = await asyncio.create_subprocess_exec(
            "pactl", *args, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            output, _ = await asyncio.wait_for(process.communicate(), 3)
            if process.returncode:
                raise OSError(f"pactl {args[0]} failed")
            return output.decode().strip()
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()

    async def start(self):
        source, sink = await asyncio.gather(
            self.pactl("get-default-source"), self.pactl("get-default-sink")
        )
        self.module_id = await self.pactl(
            "load-module", "module-echo-cancel", f"source_name={self.source}",
            f"sink_name={self.sink}", f"source_master={source}", f"sink_master={sink}",
            "aec_method=webrtc", "rate=48000", "channels=1",
        )
        try:
            sources, sinks = await asyncio.gather(
                self.pactl("list", "short", "sources"), self.pactl("list", "short", "sinks")
            )
            if self.source not in sources.split() or self.sink not in sinks.split():
                raise OSError("PipeWire did not expose the echo cancellation nodes")
        except BaseException:
            await self.stop()
            raise

    async def stop(self):
        if self.module_id:
            await self.pactl("unload-module", self.module_id)
            self.module_id = None
