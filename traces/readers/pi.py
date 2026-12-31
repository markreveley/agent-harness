"""Pi: ~/.pi/agent/sessions/<folder>/<time>_<session>.jsonl.

Entries form a tree, so one file can hold several branches; each entry names the one before it.
Entry IDs are eight characters, unique only within a session, so the time is added to make a run's.
A fork copies the entries with their IDs and times.
"""
import os
from pathlib import Path

from ..model import nanos, plain

PATTERNS = ["**/*.jsonl"]


def root(home):
    return Path(os.environ.get("PI_CODING_AGENT_DIR", home / ".pi/agent")) / "sessions"


def session_id(path):
    return path.stem.split("_")[-1]


def read(s, rows, path):
    runs = {}  # entry -> the run it belongs to, for going back to a branch
    for r in rows:
        kind, ts, m = r.get("type"), nanos(r.get("timestamp")), r.get("message")
        key = f"{r.get('id')}@{r.get('timestamp')}"
        if kind == "session":
            s.known += 1
            s.cwd = r.get("cwd")
            continue
        s.run = runs.get(r.get("parentId"), s.run)
        if kind == "message" and isinstance(m, dict):
            s.known += 1
            role = m.get("role")
            if role == "user":
                s.begin(key, ts, plain(m.get("content")))
            elif role == "assistant":
                if s.run is None:
                    s.begin(key, ts, "")
                sent = nanos(m.get("timestamp"))
                one = s.respond(key, ts, start=sent if sent and sent >= (s.cursor or 0) else None, model=m.get("model"),
                                provider=m.get("provider"), finish=m.get("stopReason"), **usage(m.get("usage")))
                if m.get("stopReason") == "error":
                    one.error = "provider_error"
                blocks = m.get("content") or []
                one.text = plain([b for b in blocks if b.get("type") == "text"])
                for b in blocks:
                    if b.get("type") == "toolCall":
                        s.call(one, b.get("id"), b.get("name"), ts, b.get("arguments"))
            elif role == "toolResult":
                took = m.get("durationMs")
                s.result(m.get("toolCallId"), ts, plain(m.get("content")), m.get("isError"),
                         seconds=took / 1000 if isinstance(took, (int, float)) else None)
        elif r.get("usage") and s.run is not None:  # tokens spent beside the work: a compaction, a cache kept warm
            at = s.cursor
            s.cursor = ts
            s.respond(key, ts, model=r.get("model"), provider=r.get("provider"), purpose=r.get("kind") or kind, **usage(r["usage"]))
            s.cursor = at
        runs[r.get("id")] = s.run


def usage(u):
    if not u:
        return {}
    cost = (u.get("cost") or {}).get("total")
    read, written = u.get("cacheRead") or 0, u.get("cacheWrite") or 0
    return dict(input=(u.get("input") or 0) + read + written, cache_read=read, cache_write=written,
                output=u.get("output") or 0, reasoning=u.get("reasoning"), cost=None if cost is None else float(cost))
