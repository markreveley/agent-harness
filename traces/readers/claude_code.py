"""Claude Code: ~/.claude/projects/<folder>/<session>.jsonl, and a subagent's in <session>/subagents/.

One response is spread over several records that share a message ID, each with the usage so far.
A fork copies the earlier records under a new session ID and a new prompt ID; only their `uuid` stays.
"""
import json
import os
import re
from pathlib import Path

from ..model import nanos, plain

PATTERNS = ["**/*.jsonl", "**/subagents/*.meta.json"]
# Text in the user's place that isn't a prompt: the output of a local command, and the mark of an interruption.
NOT_A_PROMPT = re.compile(r"\s*(<local-command-|<bash-std(?:out|err)>|\[Request interrupted by user)")
NOTE = re.compile(r"<system-reminder>.*?</system-reminder>\s*", re.S)
COMMAND = re.compile(r"<command-name>\s*(.*?)\s*</command-name>", re.S)
ARGUMENTS = re.compile(r"<command-args>\s*(.*?)\s*</command-args>", re.S)
NOTICE = re.compile(r"\s*<task-notification>")  # Claude Code tells the model that background work ended
SHELL = re.compile(r"\s*<bash-input>(.*?)</bash-input>", re.S)


def as_typed(text):
    """The prompt as the operator typed it, and whether it surely was one. A command may be for the model, as `/end`
    is, or for Claude Code alone, as `/clear` is: only an answer tells."""
    shell, command = SHELL.match(text), COMMAND.search(text)
    if shell:
        return "!" + shell[1].strip(), False
    if command and text.lstrip().startswith("<command-"):
        arguments = ARGUMENTS.search(text)
        return f"{command[1]} {arguments[1] if arguments else ''}".strip(), False
    typed = NOTE.sub("", text).strip()
    return (typed, True) if typed else (text, False)


def root(home):
    return Path(os.environ.get("CLAUDE_CONFIG_DIR", home / ".claude")) / "projects"


def session_id(path):
    return path.stem


def read(s, rows, path):
    if path.parent.name == "subagents":
        s.parent_session, s.subagent = path.parents[1].name, "subagent"
        meta = path.with_name(re.sub(r"\.kept-\d+$", "", path.stem) + ".meta.json")
        if meta.exists():
            about = json.loads(meta.read_text(encoding="utf-8"))
            s.parent_call, s.subagent = about.get("toolUseId"), about.get("agentType") or s.subagent
    asked = {}  # when each request was sent
    for r in rows:
        kind, ts = r.get("type"), nanos(r.get("timestamp"))
        s.cwd, s.branch = s.cwd or r.get("cwd"), s.branch or r.get("gitBranch")
        if kind == "api-request":
            asked[r.get("id")] = ts
        s.known += "sessionId" in r or kind in ("summary", "file-history-snapshot")
        about = r.get("attachment")
        if kind == "attachment" and isinstance(about, dict) and about.get("type") == "queued_command":
            text = plain(about.get("prompt")).strip()
            origin = about.get("origin") or {"kind": "human"}  # older versions don't say
            if text and isinstance(origin, dict) and origin.get("kind") == "human" and about.get("commandMode") == "prompt" and not about.get("isMeta"):
                if s.run is None:
                    s.begin(r.get("uuid") or r.get("timestamp"), ts, text)
                else:  # said while the agent was at work
                    s.run.prompt, s.run.typed = f"{s.run.prompt}\n{text}".strip(), True
            continue
        m = r.get("message")
        if kind not in ("user", "assistant") or not isinstance(m, dict):
            continue
        content = m.get("content")
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content or []
        if kind == "user":
            for b in blocks:
                if b.get("type") == "tool_result":
                    s.result(b.get("tool_use_id"), ts, plain(b.get("content")), b.get("is_error"))
                    about = r.get("toolUseResult")
                    if isinstance(about, dict) and about.get("agentId"):
                        s.children[f"agent-{about['agentId']}"] = b.get("tool_use_id")
            text = plain([b for b in blocks if b.get("type") == "text"])
            if NOTICE.match(text):  # the run that started the work goes on
                s.cursor = ts or s.cursor
                continue
            if text.strip() and not r.get("isMeta") and not r.get("isCompactSummary") and not NOT_A_PROMPT.match(text):
                s.begin(r.get("uuid") or r.get("timestamp"), ts, *as_typed(text))
            continue
        if s.run is None:
            s.begin(r.get("uuid") or r.get("timestamp"), ts, "")
        if m.get("model") == "<synthetic>":  # written by Claude Code itself, mostly when a request failed
            if r.get("isApiErrorMessage"):
                s.respond(r["uuid"], ts, provider="anthropic", error=str(r.get("error") or "api_error"), text=plain(content))
            continue
        u = m.get("usage") or {}
        read, written = u.get("cache_read_input_tokens") or 0, u.get("cache_creation_input_tokens") or 0
        one = s.respond(m.get("id") or r.get("uuid"), ts, start=asked.get(r.get("requestRef")), model=m.get("model"),
                        provider="anthropic", finish=m.get("stop_reason"), id=m.get("id"))
        if u and (u.get("output_tokens") or 0) >= (one.output or 0):
            one.input, one.cache_read, one.cache_write = (u.get("input_tokens") or 0) + read + written, read, written
            one.output = u.get("output_tokens") or 0
            one.reasoning = (u.get("output_tokens_details") or {}).get("thinking_tokens")
        for b in blocks:
            if b.get("type") == "text" and b["text"].strip():
                one.text = f"{one.text}\n{b['text']}".strip()
            elif b.get("type") == "tool_use":
                s.call(one, b.get("id"), b.get("name"), ts, b.get("input"))
