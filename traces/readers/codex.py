"""Codex: ~/.codex/sessions/YYYY/MM/DD/rollout-<time>-<thread>.jsonl, and archived_sessions/.

A turn has an ID of its own, which is the run's. The items of a response come first and its token count after them.
A fork's log starts empty and names the thread it came from. A subagent's names its parent, and the parent's
`spawn_agent` call returns the subagent's thread ID.
"""
import os
import re
from pathlib import Path

from ..model import nanos, plain

PATTERNS = ["*sessions/**/rollout-*.jsonl"]
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
EXIT = re.compile(r"(?:exited with code |Exit code: |\"exit_code\": ?)(-?\d+)")
# Codex sends its own context (AGENTS.md, the environment, notices about subagents) in the user's place.
NOT_A_PROMPT = re.compile(r"\s*(<[a-z_]+>|# AGENTS\.md instructions)")


def root(home):
    return Path(os.environ.get("CODEX_HOME", home / ".codex"))


def session_id(path):
    found = UUID.findall(path.stem)
    return found[0] if found else path.stem


def read(s, rows, path):
    rows = list(rows)
    exact = any(r.get("type") == "token_usage_record" for r in rows)  # older versions have only running counts
    model = provider = turn = None
    now, last_total, first = None, None, True  # now: the response whose items are being read

    def ensure(ts):
        nonlocal now
        if s.run is None:
            s.begin(turn or f"{s.id}:{ts}", ts, "")
        if now is None:
            now = s.respond(f"{s.run.key}:{len(s.run.responses) + 1}", ts, model=model, provider=provider)
        return now

    def count(u, ts, response_id=None):
        nonlocal now
        target = now or (list(s.run.responses.values())[-1] if s.run and s.run.responses else None)
        if target is None:
            return
        target.input, target.output = u.get("input_tokens") or 0, u.get("output_tokens") or 0
        target.cache_read, target.cache_write = u.get("cached_input_tokens"), u.get("cache_write_input_tokens")
        target.reasoning = u.get("reasoning_output_tokens")
        if response_id:
            s.run.responses[response_id] = s.run.responses.pop(target.key)
            target.key = target.id = response_id
        now = None

    for r in rows:
        kind, p, ts = r.get("type"), r.get("payload") or {}, nanos(r.get("timestamp"))
        t = p.get("type")
        if kind == "session_meta":
            s.known += 1
            if first:
                first, s.cwd, provider = False, p.get("cwd"), p.get("model_provider")
                s.branch, s.parent_session = (p.get("git") or {}).get("branch"), p.get("parent_thread_id")
                own = p.get("source")
                own = own.get("subagent") or own.get("internal") if isinstance(own, dict) else None
                if s.parent_session or own:  # one that Codex started itself, to review its own work, has no parent
                    kind_ = own.get("other") if isinstance(own, dict) else own
                    s.subagent = p.get("agent_role") or kind_ or "subagent"
        elif kind == "turn_context":
            s.known += 1
            model = p.get("model") or model
            turn = p.get("turn_id") or turn
        elif kind == "response_item":
            s.known += 1
            text = plain(p.get("content"))
            if t == "message" and p.get("role") == "user":
                if not text.strip() or NOT_A_PROMPT.match(text):
                    continue
                now = None
                turn = (p.get("internal_chat_message_metadata_passthrough") or {}).get("turn_id") or turn
                if s.run is not None and turn and s.run.key == turn:  # said while the agent was at work
                    s.run.prompt += "\n" + text
                else:
                    s.begin(turn or f"{s.id}:{r.get('timestamp')}", ts, text)
            elif t == "message" and p.get("role") == "assistant" and text.strip():
                one = ensure(ts)
                one.text, one.end = f"{one.text}\n{text}".strip(), ts
                s.cursor = ts
            elif t in ("function_call", "custom_tool_call", "local_shell_call"):
                one = ensure(ts)
                one.end = s.cursor = ts
                s.call(one, p.get("call_id"), p.get("name") or t, ts, p.get("arguments") or p.get("input") or p.get("action"))
            elif t in ("function_call_output", "custom_tool_call_output"):
                now = None
                out, call = plain(p.get("output")), s.open.get(p.get("call_id"))
                code = EXIT.search(out[:2000])
                s.result(p.get("call_id"), ts, out, code and code[1] != "0")
                if call and call.name == "spawn_agent":
                    s.children.update((child, call.key) for child in UUID.findall(out))
        elif kind == "token_usage_record" and p.get("usage"):
            count(p["usage"], ts, p.get("response_id"))
        elif kind == "event_msg" and t == "token_count" and not exact:
            info = p.get("info") or {}
            total = (info.get("total_token_usage") or {}).get("total_tokens")
            if info.get("last_token_usage") and (total is None or total != last_total):  # the same total again is a repeat
                count(info["last_token_usage"], ts)
            last_total = total
