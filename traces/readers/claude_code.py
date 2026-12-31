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
NOT_A_PROMPT = re.compile(r"\s*(<local-command-|\[Request interrupted by user)")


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
            if text.strip() and not r.get("isMeta") and not r.get("isCompactSummary") and not NOT_A_PROMPT.match(text):
                s.begin(r.get("uuid") or r.get("timestamp"), ts, text)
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
