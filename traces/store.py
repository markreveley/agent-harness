"""Makes the store, `traces.db`, from the copied logs: SQLite, one row for each span."""
import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime, timezone

from . import conventions as c
from .imports import read_exports, read_transcripts
from .model import Session, nanos
from .readers import READERS

SCHEMA = f"""
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE problems(path TEXT, line INTEGER, problem TEXT);
CREATE TABLE transcripts(session TEXT PRIMARY KEY, path TEXT);
-- Times are nanoseconds since 1970. attributes and content are JSON objects keyed by OpenTelemetry's names.
CREATE TABLE spans(span_id TEXT PRIMARY KEY, trace_id TEXT NOT NULL, parent_id TEXT, agent TEXT NOT NULL, session TEXT NOT NULL,
  name TEXT NOT NULL, kind INTEGER, start INTEGER NOT NULL, end INTEGER NOT NULL, status INTEGER, attributes TEXT NOT NULL,
  content TEXT NOT NULL);
CREATE INDEX spans_trace ON spans(trace_id, start);
CREATE INDEX spans_start ON spans(start);
-- The same rows, one view for each kind of span, for asking questions without the long names.
CREATE VIEW runs AS SELECT trace_id, span_id, parent_id, agent, session, json_extract(attributes, '$."{c.AGENT_NAME}"') AS name, start, end,
  (end-start)/1e9 AS seconds, json_extract(json_extract(content, '$."{c.INPUT_MESSAGES}"'), '$[0].parts[0].content') AS prompt, json_extract(content, '$."{c.CWD}"') AS cwd,
  json_extract(attributes, '$."{c.SUBAGENT}"') IS NOT NULL AS subagent,
  json_extract(content, '$."{c.BRANCH}"') AS branch FROM spans WHERE json_extract(attributes, '$."{c.OPERATION}"')='{c.RUN}';
CREATE VIEW responses AS SELECT trace_id, span_id, parent_id, agent, session, json_extract(attributes, '$."{c.MODEL}"') AS model, start, end,
  (end-start)/1e9 AS seconds, json_extract(attributes, '$."{c.INPUT}"') AS input, json_extract(attributes, '$."{c.CACHE_READ}"') AS cache_read,
  json_extract(attributes, '$."{c.CACHE_WRITE}"') AS cache_write, json_extract(attributes, '$."{c.OUTPUT}"') AS output,
  json_extract(attributes, '$."{c.REASONING}"') AS reasoning, json_extract(attributes, '$."{c.COST}"') AS cost, status={c.ERROR} AS failed
  FROM spans WHERE json_extract(attributes, '$."{c.OPERATION}"')='{c.CHAT}';
CREATE VIEW calls AS SELECT trace_id, span_id, parent_id, agent, session, json_extract(attributes, '$."{c.TOOL_NAME}"') AS tool, start, end,
  (end-start)/1e9 AS seconds, status={c.ERROR} AS failed, json_extract(attributes, '$."{c.UNFINISHED}"') IS NOT NULL AS unfinished,
  json_extract(content, '$."{c.ARGUMENTS}"') AS arguments, json_extract(content, '$."{c.RESULT}"') AS result
  FROM spans WHERE json_extract(attributes, '$."{c.OPERATION}"')='{c.TOOL}';
"""

SECRET = re.compile(
    r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}|(?:pk|sk)-lf-[A-Za-z0-9-]{8,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}"
    r"|xox[abprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S)


def digest(length, *parts):
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:length]


def read_logs(raw, problems):
    """Every session in the copied logs."""
    sessions = []
    for agent, reader in READERS.items():
        for path in sorted((raw / agent).glob("**/*.jsonl")):
            relative = str(path.relative_to(raw))
            s = Session(agent, re.sub(r"\.kept-\d+$", "", reader.session_id(path)), relative)
            count = 0

            def rows():
                nonlocal count
                with open(path, encoding="utf-8", errors="replace") as f:
                    for n, line in enumerate(f, 1):
                        try:
                            record = json.loads(line) if line.strip() else None
                        except ValueError:
                            problems.append((relative, n, "not JSON (a log that is still being written ends like this)"))
                            continue
                        if isinstance(record, dict):
                            count += 1
                            s.began = s.began or nanos(record.get("timestamp"))
                            yield record
            try:
                reader.read(s, rows(), path)
                s.finish()
            except Exception as e:  # the forms change: one odd log must not stop the rest
                problems.append((relative, 0, f"the reader stopped: {type(e).__name__}: {e}"))
            else:
                if count and not s.known:
                    problems.append((relative, 0, "no record in it has a form the reader knows"))
            sessions.append(s)
    return sessions


def read_all(raw, problems):
    """Every session, the earliest file first, and the path of each transcript by the session it is of."""
    sessions = read_logs(raw, problems) + read_exports(raw, problems)
    transcripts = read_transcripts(raw, problems)
    logged = {s.id for s in sessions}
    sessions += [s for s in transcripts if s.id not in logged]
    return sorted(sessions, key=lambda s: (s.began or 0, s.path)), {s.id: s.path for s in transcripts}


def merge(sessions):
    """Each run once, with the session that had it first. A fork or a rewritten log repeats runs, whole or in part."""
    merged = {}
    for s in sessions:
        for run in s.runs.values():
            _, kept = merged.setdefault((s.agent, run.key), (s, run))
            if kept is run:
                continue
            if run.prompt.startswith(kept.prompt):  # more was said in the fork, while the agent was at work
                kept.prompt = run.prompt
            for key, r in run.responses.items():
                if key not in kept.responses or (r.output or 0) > (kept.responses[key].output or 0):
                    kept.responses[key] = r
            for key, call in run.calls.items():
                if key not in kept.calls or (kept.calls[key].end is None and call.end is not None):
                    kept.calls[key] = call
    return merged


def spans(sessions):
    """The rows of the store. An ID is a hash of what the log itself calls the thing, so it is the same every time."""
    merged = merge(sessions)
    called = {(s.agent, call.key): (key, run) for key, (s, run) in merged.items() for run in [run] for call in run.calls.values()}
    children = {(s.agent, child): call for s in sessions for child, call in s.children.items()}

    def call_id(agent, run, call):
        return digest(16, agent, "call", run.key, call)

    def parent(key):
        s, _ = merged[key]
        call = s.parent_call or children.get((s.agent, s.id))
        above = called.get((s.agent, call))
        return (above[0], call) if above and above[0] != key else (None, None)

    def trace(key):
        seen = []
        while key is not None and key not in seen:
            seen.append(key)
            key = parent(key)[0]
        return digest(32, *seen[-1])

    done = set()
    for key, (s, run) in merged.items():
        trace_id, run_id = trace(key), digest(16, s.agent, "run", run.key)
        above, call = parent(key)
        steps = [t for r in run.responses.values() if not r.purpose for t in (r.start, r.end)]
        steps += [t for call_ in run.calls.values() for t in (call_.start, call_.end)]
        times = [t for t in [run.start, *steps] if t]
        start = run.start or min(times, default=s.began or 0)
        last = max(times, default=start)
        rows = [(run_id, call_id(s.agent, merged[above][1], call) if above else None, {**c.run_span(s, run), "start": start, "end": last})]
        rows += [(digest(16, s.agent, "response", r.key), run_id, c.response_span(s, r)) for r in run.responses.values()]
        rows += [(call_id(s.agent, run, k.key), run_id, c.call_span(s, k, last)) for k in run.calls.values()]
        for span_id, parent_id, span in rows:
            if span_id in done:  # one response, logged under two prompts
                continue
            done.add(span_id)
            begin = span["start"] or start
            yield (span_id, trace_id, parent_id, s.agent, s.id, span["name"], span["kind"], begin, max(begin, span["end"] or begin),
                   span["status"], json.dumps(span["attributes"], ensure_ascii=False),
                   json.dumps({k: SECRET.sub("[secret]", v) for k, v in span["content"].items()}, ensure_ascii=False))


def build(store):
    """Make the store again, whole. Returns (runs, spans, problems)."""
    target, part, problems = store / "traces.db", store / "traces.db.part", []
    sessions, transcripts = read_all(store / "raw", problems)
    rows = list(spans(sessions))
    store.mkdir(parents=True, exist_ok=True)
    part.unlink(missing_ok=True)
    os.close(os.open(part, os.O_CREAT | os.O_WRONLY, 0o600))
    db = sqlite3.connect(part)
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO spans VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    db.executemany("INSERT INTO problems VALUES(?,?,?)", problems)
    db.executemany("INSERT INTO transcripts VALUES(?,?)", transcripts.items())
    db.executemany("INSERT INTO meta VALUES(?,?)", [
        ("conventions", c.RELEASE), ("built", datetime.now(timezone.utc).isoformat(timespec="seconds"))])
    runs = db.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
    db.commit()
    db.close()
    part.replace(target)
    return runs, len(rows), problems


def connect(store):
    path = store / "traces.db"
    if not path.exists():
        raise SystemExit(f"nothing in {store} yet: run `traces update` first")
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='transcripts' AND EXISTS (SELECT 1 FROM sqlite_master WHERE name='spans')").fetchone():
        db.close()
        raise SystemExit(f"{path} was made by another program or an older version: run `traces build` to make it again from the logs")
    db.row_factory = sqlite3.Row
    return db
