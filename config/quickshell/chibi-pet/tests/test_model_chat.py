import asyncio
import tempfile
import unittest
from unittest.mock import patch

from aiohttp import web
import daemon
import model_chat
from chat_store import ChatStore


class ModelLifecycle(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = ChatStore(tmp.name)
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.messages = []
        app = web.Application()
        async def catalog(request):
            self.auth = request.headers.get("Authorization")
            return web.json_response({"data": [{"id": "example"}]})
        app.router.add_get("/custom/v1/models", catalog)
        app.router.add_post("/custom/v1/chat/completions", self.respond)
        app.router.add_post("/chat/completions", self.respond)
        runner = web.AppRunner(app)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        self.enterContext(patch.dict(model_chat.PROVIDERS, ollama=(f"http://127.0.0.1:{runner.addresses[0][1]}", "test")))
        self.enterContext(patch.object(daemon, "HISTORY", self.store))

    async def respond(self, request):
        body = await request.json()
        self.auth = request.headers.get("Authorization")
        self.messages = body["messages"]
        if not body["stream"]:
            return web.json_response({"choices": [{"message": {"content":"OK"}}]})
        text = self.messages[-1]["content"]
        if text == "wait":
            self.entered.set()
            await self.release.wait()
        data = 'data: {"choices":[{"delta":{"content":"hello"},"finish_reason":null}]}\n\n'
        if text != "disconnect":
            data += 'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'
        return web.Response(text=data, content_type="text/event-stream")

    async def test_cold_cancel_disconnect_restart_and_restore(self):
        agent = daemon.DirectChatAdapter()
        self.assertEqual((await agent.prompt("first"))["text"], "hello")
        pending = asyncio.create_task(agent.prompt("wait"))
        await asyncio.wait_for(self.entered.wait(), 2)
        await agent.cancel()
        self.assertEqual((await pending)["status"], "cancelled")
        self.release.set()
        self.assertFalse((await agent.prompt("disconnect"))["ok"])
        restarted = daemon.DirectChatAdapter()
        self.assertTrue((await restarted.prompt("again"))["ok"])
        self.assertEqual([m["content"] for m in self.messages[1:]], ["first", "hello", "again"])
        await restarted.reset()
        archive = self.store.archives(restarted.thread())[0]["id"]
        self.assertEqual(len((await restarted.reset(archive))["turns"]), 2)

    async def test_custom_url_key_and_history_isolation(self):
        url = model_chat.PROVIDERS["ollama"][0] + "/custom/v1"
        cfg = model_chat.draft(self.store, {"url": url + "/", "model": "example", "key": "testing"})
        self.assertEqual(await model_chat.models(cfg), ["example"])
        self.assertEqual(self.auth, "Bearer testing")
        await model_chat.check(cfg)
        self.assertFalse(self.store.path("model_connection").exists())
        model_chat.save(self.store, cfg)
        self.assertNotIn("testing", str(model_chat.configuration(self.store)))
        agent = daemon.DirectChatAdapter()
        self.assertTrue((await agent.prompt("hello"))["ok"])
        self.assertEqual(self.auth, "Bearer testing")
        old = agent.thread()
        other = model_chat.draft(self.store, {"url": url + "/other", "model": "example"})
        self.assertEqual(model_chat.headers(other), {})
        model_chat.save(self.store, other)
        self.assertNotEqual(old, agent.thread())
