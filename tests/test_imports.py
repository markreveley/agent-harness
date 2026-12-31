"""Tests of what is imported, and of the agent no real log was to be had for. Each cites the scenario it checks."""
import json
import unittest
import zipfile

from test_traces import FIRST, FORKED, Traces as Base


def node(parent, role, text, at=1796083200.0):
    return {"parent": parent, "message": {"author": {"role": role}, "create_time": at, "content": {"parts": [text]}, "metadata": {"model_slug": "gpt-x"}}}


class Imports(Base):
    def file(self, name, chats, member=None):
        path = self.home / name
        if member:
            with zipfile.ZipFile(path, "w") as z:
                z.writestr(member, json.dumps(chats))
        else:
            path.write_text(json.dumps(chats))
        return str(path)

    def transcript(self, name, text, folder="notes"):
        path = self.home / folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return str(self.home / folder)

    # [TRACES-7.1] [TRACES-7.3]
    def test_chatgpt(self):
        chat = {"conversation_id": "g1", "current_node": "3", "mapping": {
            "0": {"parent": None, "message": None}, "1": node("0", "user", "q"), "2": node("1", "assistant", "first try"), "3": node("1", "assistant", "second try")}}
        self.assertIn("1 chats", self.traces("import", self.file("a.zip", [chat], "export/conversations-000.json")))
        self.assertEqual(self.ask("SELECT agent, session, prompt FROM runs"), [("chatgpt", "g1", "q")])
        [(content,)] = self.ask("SELECT content FROM spans WHERE name='chat gpt-x'")
        self.assertIn("second try", content)
        chat["mapping"].update({"4": node("3", "user", "more", 1796083300.0), "5": node("4", "assistant", "yes", 1796083301.0)})
        chat["current_node"] = "5"
        self.traces("import", self.file("b.zip", [chat], "conversations.json"))
        self.assertEqual(self.ask("SELECT prompt FROM runs ORDER BY start"), [("q",), ("more",)])
        self.assertEqual(self.ask("SELECT COUNT(*) FROM responses"), [(2,)])

    # [TRACES-7.2]
    def test_claude(self):
        self.traces("import", self.file("conversations.json", [{"uuid": "c1", "chat_messages": [
            {"uuid": "m1", "sender": "human", "text": "yo", "created_at": "2026-12-01T00:00:00.123456Z"},
            {"uuid": "m2", "sender": "assistant", "content": [{"type": "text", "text": "hey"}], "created_at": "2026-12-01T00:00:04.123456Z"}]}]))
        self.assertEqual(self.ask("SELECT agent, session, prompt, seconds FROM runs"), [("claude-app", "c1", "yo", 4.0)])
        self.assertEqual(self.ask("SELECT COUNT(*) FROM responses"), [(1,)])

    # [TRACES-7.4]
    def test_some_other_file(self):
        for path in (self.file("x.zip", [], "photos.json"), self.file("y.json", {"a": 1}), str(self.home / "gone")):
            self.traces("import", path, fails=True)
        empty = self.home / "empty"
        empty.mkdir()
        self.assertIn("no transcripts", self.traces("import", str(empty), fails=True))
        self.assertFalse(self.store.exists())

    # [TRACES-8.1]
    def test_a_transcript_with_no_log(self):
        text = "# A chat: Conversation Transcript\n\n- session: none\n\n## User (2026-12-02 09:00)\n\nhello\n\n## Claude\n\nhi\n\n## User (2026-12-03)\n\nbye\n"
        folder = self.transcript("2026-12-02_chat.md", text)
        self.transcript("README.md", "# Notes\n\n## User\n\nnot a transcript\n")
        self.assertIn("1 transcripts", self.traces("import", folder))
        self.assertEqual(self.ask("SELECT agent, session, prompt, date(start/1000000000,'unixepoch') FROM runs ORDER BY start"),
                         [("transcript", "2026-12-02_chat", "hello", "2026-12-02"), ("transcript", "2026-12-02_chat", "bye", "2026-12-03")])
        before = self.ask("SELECT span_id FROM spans ORDER BY 1")
        (self.home / "notes/2026-12-02_chat.md").unlink()
        self.transcript("moved/2026-12-02_chat.md", text)
        self.traces("import", folder)
        self.assertEqual(self.ask("SELECT span_id FROM spans ORDER BY 1"), before)

    # [TRACES-8.2] [TRACES-8.3]
    def test_transcripts_and_logs(self):
        self.fixtures(".claude")
        self.traces("update")
        self.assertNotIn("without a transcript", self.traces("report", "--days", "0"))
        folder = self.transcript("t.md", f"---\ntype: thread\nsession: {FIRST}\n---\n\n**User:** DELEGATE this\n\n**Assistant:** Done.\n")
        self.traces("import", folder)
        self.assertEqual(self.ask("SELECT DISTINCT agent FROM runs"), [("claude-code",)])
        listed = self.traces("report", "--days", "0").split("Sessions without a transcript")[1]
        self.assertRegex(listed, rf"{FORKED} +claude-code .* 1 +LIST forked")
        self.assertNotIn(FIRST, listed)
        self.assertNotIn("agent-", listed)

    # [TRACES-9.1]
    def test_agy(self):
        path = self.home / ".gemini/antigravity-cli/brain/conv1/.system_generated/logs/transcript_full.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text("\n".join(json.dumps(r) for r in [
            {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "created_at": "2026-12-01T00:00:00Z", "content": "<USER_REQUEST>\ngo\n</USER_REQUEST><X>y</X>"},
            {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "created_at": "2026-12-01T00:00:01Z", "content": "ok", "model": "g", "input_tokens": 5,
             "output_tokens": 2, "tool_calls": [{"name": "run_command", "args": {"c": "x"}}]},
            {"step_index": 2, "source": "MODEL", "type": "RUN_COMMAND", "status": "ERROR", "created_at": "2026-12-01T00:00:03Z", "content": "boom"}]))
        self.traces("update")
        self.assertEqual(self.ask("SELECT agent, session, prompt, seconds FROM runs"), [("agy", "conv1", "go", 3.0)])
        self.assertEqual(self.ask("SELECT model, input, output, seconds FROM responses"), [("g", 5, 2, 1.0)])
        self.assertEqual(self.ask("SELECT tool, arguments, result, failed, seconds FROM calls"), [("run_command", '{"c": "x"}', "boom", 1, 2.0)])


def load_tests(loader, tests, pattern):
    """Only this file's own tests, not the ones the base class brings along."""
    names = [n for n in vars(Imports) if n.startswith("test_")]
    return unittest.TestSuite(Imports(n) for n in names)


if __name__ == "__main__":
    unittest.main()
