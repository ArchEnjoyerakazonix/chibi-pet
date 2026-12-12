import asyncio
import sys
import unittest

from daemon import BaseAgentAdapter


class StubAgent(BaseAgentAdapter):
    def __init__(self):
        super().__init__("stub", "Stub", "")

    async def check_available(self):
        return True, sys.executable

    def get_cmd(self):
        return [sys.executable, "-u", "-c", """
import json
import sys
for line in sys.stdin:
    request = json.loads(line)
    method = request.get('method')
    if method == 'initialize':
        result = {'protocolVersion': 1}
    elif method == 'session/new':
        result = {'sessionId': 'stub-session'}
    elif method == 'session/prompt':
        sys.exit(2)
    else:
        continue
    print(json.dumps({'jsonrpc': '2.0', 'id': request['id'], 'result': result}))
"""]


class AcpLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_disconnected_process_fails_pending_prompt_without_timeout(self):
        agent = StubAgent()
        try:
            result = await asyncio.wait_for(agent.prompt("hello"), timeout=2)
            self.assertFalse(result["ok"])
            self.assertIn("disconnected", result["error"])
            self.assertFalse(agent.is_generating)
            self.assertIsNone(agent.session_id)
        finally:
            await agent.stop()

    async def test_stale_permission_id_does_not_approve_current_request(self):
        agent = StubAgent()
        agent.pending_permission = {
            "id": 2, "options": [{"optionId": "allow", "kind": "allow_once"}]
        }
        stale = await agent.reply_permission(option_id="allow", request_id=1)
        self.assertFalse(stale["ok"])
        self.assertEqual(agent.pending_permission["id"], 2)
