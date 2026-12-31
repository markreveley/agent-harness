"""The `traces` command."""
import argparse
import contextlib
import os
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import collect, export, imports, report, store

DAY = 86_400 * 10**9


def parser():
    p = argparse.ArgumentParser(prog="traces", description="Keep what your coding agents did, as OpenTelemetry traces, and ask about it.")
    p.add_argument("--store", type=Path, default=Path(os.environ.get("AGENT_TRACES") or Path.home() / ".agent-traces"),
                   help="where the traces are kept (default: $AGENT_TRACES, or ~/.agent-traces)")
    p.add_argument("--home", type=Path, default=Path.home(), help=argparse.SUPPRESS)
    commands = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def command(name, text):
        return commands.add_parser(name, help=text, description=text)

    command("update", "copy new logs and rebuild the traces")
    one = command("collect", "copy new logs, without rebuilding")
    one.add_argument("--session", help="only the logs of the session with this ID")
    i = command("import", "add a ChatGPT or Claude data export, or a folder of transcripts, and rebuild")
    i.add_argument("path", type=Path, help="the export as you got it, or the folder")
    command("build", "rebuild the traces from the copied logs")
    r = command("report", "what each agent did")
    r.add_argument("--days", type=int, default=7, help="how far back to look (default 7; 0 for everything)")
    s = command("show", "one run, step by step")
    s.add_argument("run", help="its ID, or the start of it")
    e = command("export", "send traces to an OpenTelemetry backend; keys go in $OTEL_EXPORTER_OTLP_HEADERS")
    e.add_argument("--endpoint", required=True, help="the backend's address, such as http://localhost:4318")
    which = e.add_mutually_exclusive_group(required=True)
    which.add_argument("--day", help="the runs that started on this day, as YYYY-MM-DD")
    which.add_argument("--days", type=int, help="the runs that started in the last N days; 0 for everything")
    which.add_argument("--run", help="one run, by its ID or the start of it")
    e.add_argument("--content", action="store_true", help="send prompts, replies, tool input and output, folders and branches as well")
    return p


def since(days):
    return time.time_ns() - days * DAY if days else 0


def chosen(db, a):
    """Whole traces, chosen by when their first run started."""
    if a.run:
        where, values = "substr(trace_id,1,?)=?", (len(a.run), a.run)
    elif a.day:
        try:
            day = datetime.strptime(a.day, "%Y-%m-%d")
        except ValueError:
            raise SystemExit(f"not a day: {a.day} (write it as YYYY-MM-DD)")
        where, values = "start>=? AND start<?", [round(d.timestamp()) * 10**9 for d in (day, day + timedelta(days=1))]
    else:
        where, values = "start>=?", (since(a.days),)
    return db.execute(f"""SELECT * FROM spans WHERE trace_id IN (SELECT trace_id FROM spans WHERE parent_id IS NULL AND {where})
      ORDER BY agent, trace_id, start""", values).fetchall()


def main(argv=None):
    p = parser()
    a = p.parse_args(argv)
    place = a.store.expanduser()
    if getattr(a, "days", None) is not None and a.days < 0:
        p.error("--days can't be negative")
    if a.command in ("update", "collect"):
        session = getattr(a, "session", None)
        if session is not None and not re.fullmatch(r"[\w-]{8,}", session):
            p.error("--session needs a whole session ID")
        lines, found = collect.collect(place, a.home, session)
        print("\n".join(lines))
        if session and not found:
            raise SystemExit(f"no log found for session {session}")
    if a.command == "import":
        print(imports.take(place, a.path.expanduser()))
    if a.command in ("update", "import", "build"):
        runs, count, problems = store.build(place)
        print(f"{runs} runs, {count} spans in {place / 'traces.db'}")
        for path, n, problem in problems[:20]:
            print(f"  could not read {path}{f', line {n}' if n else ''}: {problem}")
        if len(problems) > 20:
            print(f"  and {len(problems) - 20} more, in the table `problems`")
    if a.command == "report":
        with contextlib.closing(store.connect(place)) as db:
            print(report.report(db, since(a.days)))
    if a.command == "show":
        with contextlib.closing(store.connect(place)) as db:
            print(report.show(db, a.run))
    if a.command == "export":
        with contextlib.closing(store.connect(place)) as db:
            rows = chosen(db, a)
        if not rows:
            raise SystemExit("no runs to send")
        sent, rejected, said = export.export(rows, a.endpoint, a.content)
        print(f"sent {sent} spans of {len({r['trace_id'] for r in rows})} traces" + ("" if a.content else ", without content"))
        for message in said:
            print(f"  the backend said: {message}")
        if rejected:
            raise SystemExit(f"{rejected} spans were refused")


def run():
    try:
        main()
        sys.stdout.flush()
    except BrokenPipeError:  # piped into head or less, which closed early
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
