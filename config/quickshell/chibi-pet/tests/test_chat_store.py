import tempfile
import unittest

from chat_store import ChatStore


class ChatHistory(unittest.TestCase):
    def test_thread_isolation_and_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            original = ChatStore(directory)
            thread = original.thread("codex", "/tmp/project")
            another = original.thread("codex", "/tmp/other-project")
            original.append(thread, "first question", "original context")
            original.archive(thread)
            original.write(thread, [])
            original.append(thread, "new question", "new context")

            restarted = ChatStore(directory)
            archives = restarted.archives(thread)
            self.assertEqual(restarted.context(another), "")
            self.assertEqual(len(archives), 1)
            restored = restarted.restore(thread, archives[0]["id"])
            self.assertEqual(restored[-1]["assistant"], "original context")
            self.assertIn("original context", restarted.context(thread))
            self.assertEqual(len(restarted.archives(thread)), 2)
            with self.assertRaises(ValueError):
                restarted.restore(another, archives[0]["id"])
