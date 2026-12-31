"""What has no log on this machine: the ChatGPT and Claude apps' data exports, and folders of transcripts."""
import hashlib
import json
import os
import re
import shutil
import zipfile
from pathlib import Path

from .model import Session, nanos, plain

TITLE = re.compile(r"# .*Conversation Transcript|---\ntype: thread")
TURN = re.compile(r"^## (User|Mark|Human|Claude|Assistant|ChatGPT|Codex|Gemini)\b([^\n]*)$|^\*\*(User|Assistant):\*\*", re.M)
PEOPLE = ("User", "Mark", "Human")
SESSION = re.compile(r"^-? ?session: .*?([0-9a-f]{8}-[0-9a-f-]{27})", re.M)
DATE = re.compile(r"\d{4}-\d\d-\d\d")
NOON, SECOND = 12 * 3600 * 10**9, 10**9


def take(store, path):
    """Copy an export or a folder of transcripts into the store. Returns what it took, as a sentence."""
    if path.is_dir():
        found = [f for f in sorted(path.rglob("*.md")) if ".git" not in f.parts and is_transcript(f)]
        if not found:
            raise SystemExit(f"{path}: no transcripts in it")
        # The folder is the original, so its last copy is replaced: a transcript that moved would be there twice.
        target = store / "raw/transcripts" / path.resolve().name
        shutil.rmtree(target, ignore_errors=True)
        for f in found:
            to = target / f.relative_to(path)
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, to)
        os.chmod(store, 0o700)
        return f"{len(found)} transcripts from {path}"
    if not path.is_file():
        raise SystemExit(f"{path} is not there")
    problems = []
    chats = sum(1 for _ in chats_in(path, problems))
    if not chats:
        raise SystemExit(f"{path}: no chats of ChatGPT or Claude in it")
    data = path.read_bytes()
    target = store / "raw/exports" / f"{hashlib.sha256(data).hexdigest()[:12]}-{path.name}"
    target.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(store, 0o700)
    target.write_bytes(data)
    return f"{chats} chats from {path}"


def chats_in(path, problems):
    """Each chat in an export: a zip, or a conversations.json on its own."""
    def parts():
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                for name in z.namelist():
                    if re.fullmatch(r"conversations.*\.json", Path(name).name):
                        yield z.read(name)
        elif path.suffix == ".json":
            yield path.read_bytes()
    try:
        for body in parts():
            chats = json.loads(body)
            for chat in chats if isinstance(chats, list) else []:
                if isinstance(chat, dict) and ("mapping" in chat or "chat_messages" in chat):
                    yield chat
    except (ValueError, OSError, zipfile.BadZipFile) as e:
        problems.append((path.name, 0, f"{type(e).__name__}: {e}"))


def read_exports(raw, problems):
    sessions = []
    for path in sorted((raw / "exports").glob("*")):
        for chat in chats_in(path, problems):
            try:
                sessions.append((chatgpt if "mapping" in chat else claude)(chat, f"exports/{path.name}"))
            except Exception as e:  # one odd chat must not stop the rest
                problems.append((f"exports/{path.name}", 0, f"a chat was skipped: {type(e).__name__}: {e}"))
    return sessions


def said(s, person, key, ts, text, **values):
    if person:
        s.begin(key, ts, text)
        return
    if s.run is None:
        s.begin(key, ts, "")
    s.respond(key, ts, text=text, **values)


def chatgpt(chat, path):
    """A tree of messages, in which a reply made again is a second branch. The one last on screen ends at current_node."""
    s = Session("chatgpt", chat.get("conversation_id") or chat["id"], path, began=nanos(chat.get("create_time")))
    nodes, at, branch = chat["mapping"], chat.get("current_node"), []
    while at in nodes and at not in branch:
        branch.append(at)
        at = nodes[at].get("parent")
    for key in reversed(branch):
        m = nodes[key].get("message") or {}
        role, text = (m.get("author") or {}).get("role"), plain((m.get("content") or {}).get("parts"))
        if role in ("user", "assistant") and text.strip():
            said(s, role == "user", key, nanos(m.get("create_time")), text, provider="openai", model=(m.get("metadata") or {}).get("model_slug"))
    return s


def claude(chat, path):
    s = Session("claude-app", chat["uuid"], path, began=nanos(chat.get("created_at")))
    for n, m in enumerate(chat["chat_messages"]):
        text = m.get("text") or plain([b for b in m.get("content") or [] if b.get("type") == "text"])
        if text.strip():
            said(s, m.get("sender") == "human", m.get("uuid") or f"{s.id}:{n}", nanos(m.get("created_at")), text, provider="anthropic")
    return s


def is_transcript(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        if not TITLE.match(f.read(400)):
            return False
        f.seek(0)
        return TURN.search(f.read()) is not None


def read_transcripts(raw, problems):
    """One session for each transcript; of two of the same session, the longer. Only the day of a turn is known."""
    best = {}
    for path in sorted((raw / "transcripts").rglob("*.md")):
        text, relative = path.read_text(encoding="utf-8", errors="replace"), str(path.relative_to(raw))
        turns = list(TURN.finditer(text))
        if not turns:
            continue
        head = text[:turns[0].start()]
        named = SESSION.search(head)
        # Without a session's ID, the file's name stands in for it, so that a transcript keeps its IDs when it moves.
        s = Session("transcript", named[1] if named else path.stem, relative)
        day = DATE.search(path.name) or DATE.search(head) or DATE.search(relative)
        noon = (nanos(day[0]) or 0) + NOON if day else nanos(path.stat().st_mtime)
        s.began = noon
        for n, (turn, following) in enumerate(zip(turns, turns[1:] + [None])):
            dated = DATE.search(turn[2] or "")
            noon = nanos(dated[0]) + NOON if dated and nanos(dated[0]) else noon
            body = text[turn.end():following.start() if following else None].strip()
            said(s, (turn[1] or turn[3]) in PEOPLE, f"{s.id}:{n}", noon + n * SECOND, body)
        if s.id not in best or len(best[s.id][1]) < len(turns):
            best[s.id] = (s, turns)
    return [s for s, _ in best.values()]
