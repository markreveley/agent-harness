"""Tests of what counts as a prompt of the operator's. Each cites the scenario it checks."""
import json
import unittest

from test_traces import FIRST, FORKED, Traces as Base


class Prompts(Base):
    # [TRACES-10.1] [TRACES-10.2] [TRACES-10.3]
    def test_claude_code(self):
        self.log([
            self.prompt("a", "<bash-input>cd ..</bash-input>"), self.prompt("b", "<bash-stdout></bash-stdout><bash-stderr></bash-stderr>"),
            self.prompt("c", "<command-name>/autocompact</command-name>\n<command-message>autocompact</command-message>\n<command-args></command-args>"),
            self.prompt("d", "<local-command-stdout>on</local-command-stdout>"),
            self.prompt("e", "<system-reminder>\nThe user started this session with x\n</system-reminder>"),
            self.prompt("f", "<system-reminder>\na note\n</system-reminder>\nfix the bug", at="2026-12-01T10:01:00Z"), self.reply("m1", at="2026-12-01T10:01:02Z"),
            self.prompt("g", "<command-message>end</command-message>\n<command-name>/end</command-name>\n<command-args>dev now</command-args>", at="2026-12-01T10:02:00Z"),
            self.reply("m2", at="2026-12-01T10:02:02Z"),
            self.prompt("h", "one it never got to", at="2026-12-01T10:03:00Z")])
        self.traces("update")
        self.assertEqual(self.ask("SELECT prompt FROM runs ORDER BY start"), [("fix the bug",), ("/end dev now",), ("one it never got to",)])

    # [TRACES-10.5] [TRACES-10.6]
    def test_claude_code_while_at_work(self):
        def queued(uuid, text, at, kind):
            return {"type": "attachment", "uuid": uuid, "sessionId": FIRST, "timestamp": at, "attachment": {
                "type": "queued_command", "prompt": text, "commandMode": "prompt", "origin": {"kind": kind}}}
        note = "<task-notification>\n<task-id>1</task-id>\n</task-notification>"
        self.log([
            self.prompt("a", "build it"), self.reply("m1", at="2026-12-01T10:00:02Z"),
            queued("q1", "test it too", "2026-12-01T10:00:03Z", "human"), queued("q2", "from another agent", "2026-12-01T10:00:04Z", "peer"),
            self.reply("m2", at="2026-12-01T10:00:05Z"),
            self.prompt("b", note, at="2026-12-01T10:09:00Z"), self.reply("m3", at="2026-12-01T10:09:02Z")])
        self.traces("update")
        self.assertEqual(self.ask("SELECT prompt FROM runs"), [("build it\ntest it too",)])
        self.assertEqual(self.ask("SELECT COUNT(*), MAX(seconds) FROM responses"), [(3, 3.0)])  # the wait is not the model's

    # [TRACES-3.3] [TRACES-10.5]
    def test_claude_code_fork_while_at_work(self):
        def queued(origin):
            return {"type": "attachment", "uuid": "q", "sessionId": FORKED, "timestamp": "2026-12-01T10:00:03Z", "attachment": {
                "type": "queued_command", "prompt": "test it too", "commandMode": "prompt", "origin": origin}}
        before = [self.prompt("a", "build it"), self.reply("m1", at="2026-12-01T10:00:02Z")]
        self.log(before)
        self.log([*before, queued("a form not known"), queued({"kind": "human"}), self.reply("m2", at="2026-12-01T10:00:05Z")], session=FORKED)
        self.traces("update")
        self.assertEqual(self.ask("SELECT prompt FROM runs"), [("build it\ntest it too",)])
        self.assertEqual(self.ask("SELECT COUNT(*) FROM responses"), [(2,)])
        self.assertEqual(self.ask("SELECT COUNT(*) FROM problems"), [(0,)])

    # [TRACES-10.4]
    def test_codex_reviews_itself(self):
        def log(session, source, text):
            path = self.home / f".codex/sessions/2026/12/01/rollout-2026-12-01T00-00-00-{session}.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("\n".join(json.dumps(r) for r in [
                {"type": "session_meta", "payload": {"cwd": "/c", "source": source}},
                {"timestamp": "2026-12-01T00:00:01Z", "type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"text": text}]}},
                {"timestamp": "2026-12-01T00:00:02Z", "type": "response_item", "payload": {"type": "message", "role": "assistant", "content": [{"text": "ok"}]}}]))
        log(FIRST, "cli", "mine")
        for n, source in enumerate(({"subagent": {"other": "guardian"}}, {"subagent": "review"}, {"internal": "guardian"})):
            log(FIRST[:-1] + str(n + 5), source, "The following is the Codex agent history")
        notes = self.home / "notes"
        notes.mkdir()
        (notes / "2026-12-02_t.md").write_text("# T: Conversation Transcript\n\n## User\n\nhi\n\n## Claude\n\nyo\n")
        self.traces("update")
        self.traces("import", str(notes))
        out = self.traces("report", "--days", "0")
        self.assertRegex(out, r"codex +1 +3 ")
        self.assertNotIn("The following is", out)
        self.assertIn(FIRST, out.split("Sessions without a transcript")[1])
        self.assertRegex(out, r"transcript +2026-12-02 +- +hi")

    # [TRACES-9.2]
    def test_agy_cached_tokens(self):
        path = self.home / ".gemini/antigravity-cli/brain/conv1/.system_generated/logs/transcript_full.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "created_at": "2026-12-01T00:00:01Z",
                                    "content": "ok", "model": "g", "input_tokens": 5, "cache_read_tokens": 20, "output_tokens": 2}))
        self.traces("update")
        self.assertEqual(self.ask("SELECT input, cache_read FROM responses"), [(25, 20)])


def load_tests(loader, tests, pattern):
    """Only this file's own tests, not the ones the base class brings along."""
    return unittest.TestSuite(Prompts(n) for n in vars(Prompts) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
