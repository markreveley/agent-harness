"""Antigravity's command line, `agy`: ~/.gemini/antigravity-cli/brain/<session>/.system_generated/logs/transcript_full.jsonl.

Written from descriptions of the log, and seen to read two real ones. A tool's result doesn't name its call, so
results are taken in the order of the calls.
"""
import re

from ..model import nanos, plain

PATTERNS = ["*/.system_generated/logs/transcript_full.jsonl"]


def root(home):
    return home / ".gemini/antigravity-cli/brain"


def session_id(path):
    return path.parents[2].name


def read(s, rows, path):
    waiting = []
    for n, r in enumerate(rows):
        ts, text, key = nanos(r.get("created_at")), plain(r.get("content")), f"{s.id}:{r.get('step_index', n)}"
        s.known += "source" in r and "type" in r
        if str(r.get("source", "")).startswith("USER"):
            inner = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", text, re.S)
            s.begin(key, ts, (inner[1] if inner else text).strip())
            waiting = []
        elif r.get("type") == "PLANNER_RESPONSE":
            if s.run is None:
                s.begin(key, ts, "")
            fresh, cached = r.get("input_tokens"), r.get("cache_read_tokens")  # logged apart
            one = s.respond(key, ts, provider="gcp.gemini", model=r.get("model"),
                            input=None if fresh is None else fresh + (cached or 0), cache_read=cached, output=r.get("output_tokens"), text=text.strip())
            waiting = []
            for i, call in enumerate(r.get("tool_calls") or []):
                waiting.append(f"{key}:{i}")
                s.call(one, waiting[-1], call.get("name"), ts, call.get("args"))
        elif waiting and r.get("source") == "MODEL":
            s.result(waiting.pop(0), ts, text, r.get("status") == "ERROR")
