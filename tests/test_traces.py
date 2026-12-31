"""Tests of the `traces` command. Each cites the scenario of openspec/specs/agent-traces/spec.md that it checks."""
import contextlib
import http.server
import io
import json
import os
import shutil
import socket
import sqlite3
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from traces import cli, conventions as c, export, store  # noqa: E402

FORKED = "607f3d28-86d7-45b9-8f78-43458281bfdb"
FIRST = "11111111-0000-4000-8000-000000000001"
KEY = "ghp_" + "a" * 36


class Backend:
    """A stand-in for an OpenTelemetry backend, which keeps what it is sent."""
    def __init__(self, answers=()):
        self.bodies, self.headers, answers = [], [], list(answers)
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                code, extra, answer = answers.pop(0) if answers else (200, {}, b"{}")
                if code == 200:
                    outer.bodies.append((self.path, json.loads(body)))
                    outer.headers.append({k.lower(): v for k, v in self.headers.items()})
                self.send_response(code)
                for k, v in {**extra, "Content-Length": str(len(answer))}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(answer)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def spans(self):
        return [s for _, b in self.bodies for r in b["resourceSpans"] for x in r["scopeSpans"] for s in x["spans"]]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Traces(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home, self.store = Path(folder.name, "home"), Path(folder.name, "store")
        self.home.mkdir()
        gone = {k: "" for k in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "PI_CODING_AGENT_DIR", "OTEL_EXPORTER_OTLP_HEADERS")}
        env = mock.patch.dict(os.environ, {"NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"})
        env.start()
        self.addCleanup(env.stop)
        for k in gone:
            os.environ.pop(k, None)

    def fixtures(self, *agents):
        for agent in agents or (".claude", ".codex", ".pi"):
            shutil.copytree(HERE / "fixtures" / agent, self.home / agent)

    def traces(self, *args, fails=False):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            if fails:
                with self.assertRaises(SystemExit) as stopped:
                    cli.main(["--store", str(self.store), "--home", str(self.home), *args])
                return out.getvalue() + str(stopped.exception.code)
            cli.main(["--store", str(self.store), "--home", str(self.home), *args])
        return out.getvalue()

    def ask(self, sql, *values):
        db = store.connect(self.store)
        try:
            return [tuple(r) for r in db.execute(sql, values)]
        finally:
            db.close()

    def log(self, rows, session=FIRST, tail=""):
        """A Claude Code log written by hand."""
        path = self.home / f".claude/projects/p/{session}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps({"sessionId": session, **r}) + "\n" for r in rows) + tail)
        return path

    def prompt(self, uid, text="do it", at="2026-12-01T10:00:00Z", **more):
        return {"type": "user", "uuid": uid, "timestamp": at, "message": {"role": "user", "content": text}, **more}

    def reply(self, mid, *blocks, at="2026-12-01T10:00:02Z", output=5):
        return {"type": "assistant", "uuid": "u" + mid, "timestamp": at, "message": {
            "id": mid, "role": "assistant", "model": "m", "content": list(blocks) or [{"type": "text", "text": "ok"}],
            "usage": {"input_tokens": 10, "cache_read_input_tokens": 3, "cache_creation_input_tokens": 1, "output_tokens": output}}}

    def use(self, call, **arguments):
        return {"type": "tool_use", "id": call, "name": "Bash", "input": arguments}

    def result(self, call, text, at="2026-12-01T10:00:05Z", error=False):
        return {"type": "user", "uuid": "r" + call, "timestamp": at, "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": call, "content": text, "is_error": error}]}}

    # [TRACES-1.1]
    def test_a_run_with_one_tool_call(self):
        self.fixtures(".pi")
        self.traces("update")
        [(trace,)] = self.ask("SELECT trace_id FROM runs WHERE prompt='first task'")
        rows = self.ask("SELECT name, parent_id IS NULL, start, end FROM spans WHERE trace_id=? ORDER BY parent_id IS NOT NULL, start", trace)
        self.assertEqual([r[:2] for r in rows], [("invoke_agent pi", 1), ("chat faux-1", 0), ("execute_tool bash", 0), ("chat faux-1", 0)])
        day = int(datetime(2026, 12, 31, 7, 19, 26, tzinfo=timezone.utc).timestamp()) * 10**9
        # The prompt at .721, the answer that asks for the tool at .727, its result at .740 after 10 ms, the last answer at .742.
        self.assertEqual([((r[2] - day) // 10**6, (r[3] - day) // 10**6) for r in rows], [(721, 742), (721, 727), (730, 740), (740, 742)])

    # [TRACES-1.2]
    def test_a_tool_call_that_failed(self):
        self.fixtures(".pi")
        self.traces("update")
        [(status, attributes)] = self.ask("SELECT status, attributes FROM spans JOIN runs USING(trace_id) WHERE prompt='first task' AND spans.name LIKE 'execute_tool%'")
        self.assertEqual((status, json.loads(attributes)["error.type"]), (c.ERROR, "tool_error"))
        self.assertEqual(self.ask("SELECT DISTINCT status FROM spans WHERE name LIKE 'invoke_agent%'"), [(c.UNSET,)])

    # [TRACES-1.3]
    def test_a_run_cut_off(self):
        self.log([self.prompt("p1"), self.reply("m1", self.use("t1", command="sleep 9"))])
        self.traces("update")
        self.assertEqual(self.ask("SELECT tool, unfinished, failed, arguments FROM calls"), [("Bash", 1, 0, '{"command": "sleep 9"}')])
        self.assertEqual(self.ask("SELECT COUNT(*) FROM spans"), [(3,)])

    # [TRACES-1.4]
    def test_a_subagent_is_under_the_call_that_started_it(self):
        self.fixtures(".claude", ".codex")
        self.traces("update")
        rows = self.ask("""SELECT r.agent, r.prompt, k.tool, k.trace_id=r.trace_id, top.prompt FROM runs r JOIN calls k ON k.span_id=r.parent_id
          JOIN runs top ON top.span_id=k.parent_id ORDER BY 1""")
        self.assertEqual(rows, [("claude-code", "SUBTASK list the files", "Agent", 1, "DELEGATE this"),
                                ("codex", "SUBTASK list the files", "spawn_agent", 1, "DELEGATE this")])
        for meta in self.store.glob("raw/**/*.meta.json"):  # the parent's log names the subagent too
            meta.unlink()
        self.traces("build")
        self.assertEqual(self.ask("SELECT COUNT(*) FROM runs WHERE parent_id IS NOT NULL"), [(2,)])

    # [TRACES-2.1]
    def test_two_agents_one_query(self):
        self.fixtures(".pi")
        self.log([self.prompt("p1"), self.reply("m1", self.use("t1", command="x")), self.result("t1", "no", error=True)])
        self.traces("update")
        rows = self.ask("""SELECT DISTINCT agent, json_extract(attributes, '$."gen_ai.tool.name"') FROM spans
          WHERE json_extract(attributes, '$."gen_ai.operation.name"')='execute_tool' AND json_extract(attributes, '$."error.type"') IS NOT NULL ORDER BY 1""")
        self.assertEqual(rows, [("claude-code", "Bash"), ("pi", "bash")])
        self.assertEqual(self.ask("""SELECT DISTINCT json_extract(attributes, '$."agent_traces.conventions"') FROM spans WHERE parent_id IS NULL"""), [("v0.1.0",)])

    # [TRACES-2.2]
    def test_cached_tokens(self):
        self.fixtures(".claude", ".codex")  # Claude Code logs 100 + 40 read + 7 written; Codex 1000, of which 600 read
        self.traces("update")
        self.assertEqual(self.ask("SELECT DISTINCT agent, input, cache_read, cache_write FROM responses ORDER BY 1"),
                         [("claude-code", 147, 40, 7), ("codex", 1000, 600, None)])

    # [TRACES-2.3]
    def test_a_price_has_a_name_of_our_own(self):
        self.fixtures(".pi")
        self.traces("update")
        names = {n for (a,) in self.ask("SELECT attributes FROM spans") for n in json.loads(a)}
        self.assertIn("agent_traces.cost_usd", names)
        self.assertFalse([n for n in names if n.startswith("gen_ai") and "cost" in n])

    # [TRACES-3.1]
    def test_built_twice(self):
        self.fixtures()
        self.traces("update")
        first = self.ask("SELECT * FROM spans ORDER BY span_id")
        (self.store / "traces.db").unlink()
        self.traces("build")
        self.assertEqual(self.ask("SELECT * FROM spans ORDER BY span_id"), first)
        self.assertEqual(len(first), 38)

    def test_a_store_made_by_another_program(self):
        self.fixtures(".pi")
        self.traces("collect")
        other = sqlite3.connect(self.store / "traces.db")
        other.execute("CREATE TABLE sessions(id)")
        other.close()
        self.assertIn("run `traces build`", self.traces("report", fails=True))
        self.traces("build")
        self.assertEqual(self.ask("SELECT COUNT(*) FROM runs"), [(2,)])

    # [TRACES-3.2]
    def test_a_log_that_grew(self):
        rows = [self.prompt("p1"), self.reply("m1")]
        self.log(rows)
        self.traces("update")
        before = self.ask("SELECT span_id, trace_id FROM spans")
        self.log(rows + [self.prompt("p2", at="2026-12-01T11:00:00Z"), self.reply("m2", at="2026-12-01T11:00:01Z")])
        self.traces("update")
        after = self.ask("SELECT span_id, trace_id FROM spans")
        self.assertEqual((len(before), len(after), set(before) <= set(after)), (2, 4, True))

    # [TRACES-3.3]
    def test_a_fork_repeats_nothing(self):
        self.fixtures(".claude", ".pi")
        self.traces("update")
        self.assertEqual(self.ask("SELECT session, prompt FROM runs WHERE agent='claude-code' AND parent_id IS NULL ORDER BY start"),
                         [(FIRST, "DELEGATE this"), (FIRST, "LIST again"), (FORKED, "LIST forked")])
        self.assertEqual(self.ask("SELECT agent, COUNT(*), SUM(output) FROM responses GROUP BY 1"), [("claude-code", 8, 200), ("pi", 4, 18)])

    # [TRACES-3.3]
    def test_a_fork_made_in_the_middle_of_a_run(self):
        start = [self.prompt("p1"), self.reply("m1")]
        self.log(start + [self.reply("m2", at="2026-12-01T10:00:09Z")])
        self.log(start + [self.reply("m3", at="2026-12-01T10:00:20Z")], session=FORKED)
        self.traces("update")
        self.assertEqual(self.ask("SELECT COUNT(*) FROM runs"), [(1,)])
        self.assertEqual(self.ask("SELECT SUM(output) FROM responses"), [(15,)])

    def test_codex_older_logs_repeat_their_token_counts(self):
        def count(total, last):
            return {"timestamp": "2026-12-01T00:00:03Z", "type": "event_msg", "payload": {"type": "token_count", "info": {
                "total_token_usage": {"total_tokens": total}, "last_token_usage": {"input_tokens": last, "cached_input_tokens": 4, "output_tokens": 1}}}}

        def said(role, text):
            return {"timestamp": "2026-12-01T00:00:01Z", "type": "response_item", "payload": {"type": "message", "role": role, "content": [{"text": text}]}}
        path = self.home / f".codex/sessions/2026/12/01/rollout-2026-12-01T00-00-00-{FIRST}.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text("\n".join(json.dumps(r) for r in [
            {"type": "session_meta", "payload": {"cwd": "/c"}}, said("user", "a"), said("assistant", "b"), count(11, 10), count(11, 10),
            said("user", "c"), said("assistant", "d"), count(32, 20)]))
        self.traces("update")
        self.assertEqual(self.ask("SELECT input, output FROM responses ORDER BY input"), [(10, 1), (20, 1)])

    # [TRACES-4.1]
    def test_a_deleted_log(self):
        path = self.log([self.prompt("p1"), self.reply("m1"), self.reply("m2")])
        self.traces("update")
        self.log([self.prompt("p2")])  # shortened
        self.traces("update")
        self.assertEqual(self.ask("SELECT COUNT(*) FROM runs"), [(2,)])
        path.unlink()
        self.traces("update")
        self.assertEqual(self.ask("SELECT COUNT(*) FROM runs"), [(2,)])
        self.assertEqual(self.ask("SELECT SUM(output) FROM responses"), [(10,)])

    # [TRACES-4.2]
    def test_a_log_it_cannot_read(self):
        self.log([self.prompt("p1"), self.reply("m1")], tail='{"type": "assis')
        for name, text in (("odd", '{"kind": "new form"}\n'), ("broken", '{"type": "user", "sessionId": "s", "message": {"content": 5}}\n')):
            (self.home / f".claude/projects/p/{name}.jsonl").write_text(text)
        out = self.traces("update")
        self.assertRegex(out, r"p/odd\.jsonl: no record in it has a form")
        self.assertRegex(out, r"p/broken\.jsonl: the reader stopped")
        self.assertRegex(out, rf"p/{FIRST}\.jsonl, line 3: not JSON")
        self.assertEqual(self.ask("SELECT prompt FROM runs"), [("do it",)])

    # [TRACES-4.3]
    def test_one_session(self):
        self.fixtures(".claude")
        self.traces("collect", "--session", FIRST)
        self.assertEqual(sorted(p.name for p in self.store.glob("raw/**/*.jsonl")), [FIRST + ".jsonl", "agent-a4a23e2bbb736ded8.jsonl"])
        self.assertIn("no log found", self.traces("collect", "--session", "99999999-0000", fails=True))

    def secret(self):
        self.log([self.prompt("p1", "use " + KEY), self.reply("m1", self.use("t1", command="env")), self.result("t1", "TOKEN=" + KEY)])
        self.traces("update")

    def backend(self, *answers):
        b = Backend(answers)
        self.addCleanup(b.close)
        return b

    # [TRACES-5.1]
    def test_an_export(self):
        now = datetime.now(timezone.utc)
        self.log([self.prompt("p1", "PRIVATE", cwd="/PRIVATE", gitBranch="PRIVATE"), self.reply("m1", self.use("t1", command="PRIVATE")),
                  self.result("t1", "PRIVATE", error=True), self.prompt("p2", at=now.isoformat())])
        self.traces("update")
        b = self.backend()
        day = datetime(2026, 12, 1, 10, tzinfo=timezone.utc).astimezone().strftime("%Y-%m-%d")
        with mock.patch.dict(os.environ, {"OTEL_EXPORTER_OTLP_HEADERS": "x-key=a%20b"}):
            self.assertIn("sent 3 spans of 1 traces, without content", self.traces("export", "--endpoint", b.url, "--day", day))
        [(path, body)] = b.bodies
        self.assertEqual((path, b.headers[0]["x-key"]), ("/v1/traces", "a b"))
        self.assertNotIn("PRIVATE", json.dumps(body))
        spans = {s["name"]: s for s in b.spans()}
        self.assertEqual(set(spans), {"invoke_agent claude-code", "chat m", "execute_tool Bash"})
        chat, tool = spans["chat m"], spans["execute_tool Bash"]
        self.assertIn({"key": "gen_ai.usage.input_tokens", "value": {"intValue": "14"}}, chat["attributes"])
        self.assertEqual((chat["kind"], tool["status"], chat["parentSpanId"]), (3, {"code": 2}, spans["invoke_agent claude-code"]["spanId"]))
        self.assertEqual(int(tool["endTimeUnixNano"]) - int(tool["startTimeUnixNano"]), 3 * 10**9)

    # [TRACES-5.2]
    def test_an_export_with_content(self):
        self.secret()
        b = self.backend()
        self.traces("export", "--endpoint", b.url + "/v1/traces", "--days", "0", "--content")
        sent = json.dumps(b.bodies)
        self.assertNotIn(KEY, sent)
        self.assertIn("use [secret]", sent)
        self.assertIn("TOKEN=[secret]", sent)
        self.assertNotIn(KEY.encode(), (self.store / "traces.db").read_bytes())

    # [TRACES-5.3]
    def test_nothing_uses_the_network_unasked(self):
        self.fixtures()
        with mock.patch.object(socket.socket, "connect", side_effect=AssertionError("connected")), \
                mock.patch.object(socket, "getaddrinfo", side_effect=AssertionError("looked up")):
            self.traces("update")
            self.traces("report", "--days", "0")
            self.traces("show", self.ask("SELECT trace_id FROM spans LIMIT 1")[0][0])

    # [TRACES-5.4]
    def test_a_backend_that_refuses(self):
        self.secret()
        go = ("export", "--days", "0", "--endpoint")
        refused = self.backend((401, {}, b"who are you"))
        self.assertIn("answered 401 after 0 spans: who are you", self.traces(*go, refused.url, fails=True))
        elsewhere = self.backend()
        moved = self.backend((302, {"Location": elsewhere.url}, b""))
        self.assertIn("answered 302", self.traces(*go, moved.url, fails=True))
        self.assertEqual(elsewhere.bodies, [])
        partly = self.backend((200, {}, b'{"partialSuccess": {"rejectedSpans": "2", "errorMessage": "too old"}}'))
        out = self.traces(*go, partly.url, fails=True)
        self.assertIn("sent 1 spans", out)
        self.assertIn("too old", out)
        busy = self.backend((503, {"Retry-After": "0"}, b""))
        self.traces(*go, busy.url)
        self.assertEqual(len(busy.spans()), 3)

    def test_a_large_export_is_sent_in_parts(self):
        self.fixtures()
        self.traces("update")
        b = self.backend()
        with mock.patch.object(export, "SPANS", 5):
            self.traces("export", "--endpoint", b.url, "--days", "0")
        self.assertEqual(len({s["spanId"] for s in b.spans()}), 38)
        self.assertLessEqual(max(len(x["resourceSpans"][0]["scopeSpans"][0]["spans"]) for _, x in b.bodies), 5)

    # [TRACES-6.1]
    def test_a_weeks_report(self):
        now = datetime.now(timezone.utc)
        ago = lambda **t: (now - timedelta(**t)).isoformat()  # noqa: E731
        self.log([self.prompt("old", "long ago", at=ago(days=9)), self.reply("m0", at=ago(days=9), output=1000),
                  self.prompt("new", "yesterday", at=ago(days=1, seconds=100)), self.reply("m1", self.use("t1", command="make"), at=ago(days=1, seconds=90)),
                  self.result("t1", "no", at=ago(days=1), error=True)])
        out = self.traces("update") and self.traces("report", "--days", "7")
        self.assertRegex(out, r"claude-code +1 +0 +14 +3 +5 +1 +1 +-\n")
        self.assertRegex(out, r"claude-code +Bash +2m +\w{8} +\{\"command\": \"make\"\}")
        self.assertIn("yesterday", out)
        self.assertNotIn("long ago", out)
        shutil.copytree(HERE / "fixtures/.pi", self.home / ".pi")
        self.traces("update")
        self.assertRegex(self.traces("report", "--days", "0"), r"pi +2 +0 +5,480 +2,717 +18 +2 +2 +0\.00\n")

    # [TRACES-6.2]
    def test_one_run(self):
        self.fixtures(".pi", ".claude")
        self.traces("update")
        [(trace,)] = self.ask("SELECT trace_id FROM runs WHERE prompt='first task'")
        out = self.traces("show", trace[:10])
        self.assertRegex(out, r"(?s)> first task\n.*response  0\.0s.*FAILED bash  0\.0s  \{\"command\": \"ls; false\"\}\n +a\.txt Command exited.*all done")
        self.assertIn("no run starts with", self.traces("show", "zzz", fails=True))
        [(trace,)] = self.ask("SELECT trace_id FROM runs WHERE prompt='DELEGATE this'")
        self.assertRegex(self.traces("show", trace), r"(?s)Agent.*\n        .*general-purpose.*\n            .*Bash")


if __name__ == "__main__":
    unittest.main()
