"""Answers from the store, as text."""
import json
from datetime import datetime, timezone

from . import conventions as c


def clock(ns, form="%Y-%m-%d %H:%M"):
    return datetime.fromtimestamp(ns / 1e9).strftime(form)


def took(seconds):
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes = round(seconds / 60)
    return f"{minutes}m" if minutes < 60 else f"{minutes // 60}h {minutes % 60:02}m"


def when(run):
    """When a run started and how long it took. Of a transcript's only the day is known, kept as noon UTC."""
    if run["agent"] == "transcript":
        return datetime.fromtimestamp(run["start"] / 1e9, timezone.utc).strftime("%Y-%m-%d"), None
    return clock(run["start"]), took(run["seconds"])


def line(text, width):
    text = " ".join((text or "").split())
    return text if len(text) <= width else text[:width - 1] + "…"


def table(title, head, rows):
    rows = [["-" if v is None else f"{v:,}" if isinstance(v, int) else f"{v:.2f}" if isinstance(v, float) else str(v) for v in r] for r in rows]
    if not rows:
        return [title, "  none", ""]
    widths = [max(len(r[i]) for r in [head, *rows]) for i in range(len(head))]
    return [title, *("  " + "  ".join(v.ljust(w) for v, w in zip(r, widths)).rstrip() for r in [head, *rows]), ""]


def report(db, since):
    """What each agent did since a time in nanoseconds."""
    out = table("By agent", ["agent", "runs", "subagents", "input", "of it cached", "output", "tool calls", "failed", "price $"], [tuple(r) for r in db.execute("""
      WITH a AS (SELECT DISTINCT agent FROM spans WHERE start >= :t)
      SELECT agent, (SELECT COUNT(*) FROM runs r WHERE r.agent=a.agent AND start>=:t AND NOT subagent),
        (SELECT COUNT(*) FROM runs r WHERE r.agent=a.agent AND start>=:t AND subagent),
        i, cached, o, calls, failed, cost FROM a
      LEFT JOIN (SELECT agent, SUM(input) i, COALESCE(SUM(cache_read),0) cached, SUM(output) o, SUM(cost) cost FROM responses WHERE start>=:t GROUP BY 1) USING(agent)
      LEFT JOIN (SELECT agent, COUNT(*) calls, SUM(failed) failed FROM calls WHERE start>=:t GROUP BY 1) USING(agent) ORDER BY agent""", {"t": since})])
    out += table("Tools that failed", ["agent", "tool", "calls", "failed"], [tuple(r) for r in db.execute("""
      SELECT agent, tool, COUNT(*), SUM(failed) FROM calls WHERE start>=? GROUP BY 1,2 HAVING SUM(failed) ORDER BY 1, 4 DESC, 2""", (since,))])
    out += table("Slowest tool calls (waiting for your approval counts, where the log doesn't tell)", ["agent", "tool", "took", "run", "input"], [
        (r["agent"], r["tool"], took(r["seconds"]), r["trace_id"][:8], line(r["arguments"], 60)) for r in db.execute("""
      SELECT * FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY agent ORDER BY seconds DESC, span_id) n FROM calls
      WHERE start>=? AND NOT unfinished) WHERE n<=5 ORDER BY agent, n""", (since,))])
    out += table("Latest runs (`traces show RUN` prints one)", ["run", "agent", "started", "took", "prompt"], [
        (r["trace_id"][:8], r["agent"], *when(r), line(r["prompt"], 60)) for r in db.execute("""
      SELECT * FROM runs WHERE start>=? AND NOT subagent ORDER BY start DESC, span_id LIMIT 15""", (since,))])
    if db.execute("SELECT 1 FROM transcripts").fetchone():
        out += table("Sessions without a transcript", ["session", "agent", "started", "prompts", "first prompt"], [
            (r["session"], r["agent"], clock(r["first"]), r["n"], line(r["prompt"], 50)) for r in db.execute("""
          SELECT session, agent, MIN(start) first, COUNT(*) n, prompt FROM runs WHERE start>=? AND NOT subagent
          AND session NOT IN (SELECT session FROM transcripts) GROUP BY session, agent ORDER BY first DESC LIMIT 20""", (since,))])
    return "\n".join(out).rstrip()


def show(db, prefix):
    """One run, step by step, its subagents' steps under the call that started them."""
    ids = [r[0] for r in db.execute("SELECT DISTINCT trace_id FROM spans WHERE substr(trace_id,1,?)=? LIMIT 11", (len(prefix), prefix))]
    if len(ids) != 1:
        raise SystemExit("no run starts with " + prefix if not ids else f"more than one run starts with {prefix}:\n  " + "\n  ".join(ids))
    below = {}
    for r in db.execute("SELECT * FROM spans WHERE trace_id=? ORDER BY start, end, kind DESC", (ids[0],)):
        below.setdefault(r["parent_id"], []).append(r)
    known = {r["span_id"] for rows in below.values() for r in rows}
    out = []

    def put(depth, text):
        out.extend("    " * depth + part for part in text.splitlines())

    def walk(r, depth):
        a, content = json.loads(r["attributes"]), json.loads(r["content"])
        how = f"{clock(r['start'], '%H:%M:%S')}  {{}}  {took((r['end'] - r['start']) / 1e9)}"
        operation = a[c.OPERATION]
        if operation == c.RUN:
            put(depth, f"{clock(r['start'])}  {a[c.AGENT_NAME]}  {took((r['end'] - r['start']) / 1e9)}  session {r['session']}")
            put(depth, "> " + line(json.loads(content[c.INPUT_MESSAGES])[0]["parts"][0]["content"], 300))
        elif operation == c.CHAT:
            what = a.get(c.PURPOSE) or "response"
            put(depth, how.format(("FAILED " if r["status"] else "") + what) + f"  {a.get(c.MODEL, '')}  {a.get(c.INPUT, 0):,} in, {a.get(c.OUTPUT, 0):,} out")
            for part in json.loads(content.get(c.OUTPUT_MESSAGES, "[]")):
                for p in part["parts"]:
                    if p["type"] == "text":
                        put(depth + 1, line(p["content"], 300))
        else:
            mark = "FAILED " if r["status"] else "UNFINISHED " if a.get(c.UNFINISHED) else ""
            put(depth, how.format(mark + a[c.TOOL_NAME]) + "  " + line(content.get(c.ARGUMENTS), 200))
            if r["status"]:
                put(depth + 1, line(content.get(c.RESULT), 300))
        for child in below.get(r["span_id"], []):
            walk(child, depth + 1)

    for parent, rows in below.items():
        if parent is None or parent not in known:
            for r in rows:
                walk(r, 0)
    return "\n".join(out)
