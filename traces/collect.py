"""Copies the agents' logs into the store. The copies are the record: everything else is made from them."""
import os
import shutil

from .readers import READERS


def collect(store, home, session=None):
    """Copy new and changed logs. Returns a line for each agent, and how many logs were found.

    A log that got shorter was rewritten, so the longer copy is kept beside the new one.
    With a session ID, only that session's logs are copied, its subagents' among them.
    """
    raw = store / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    os.chmod(store, 0o700)
    lines, total = [], 0
    for agent, reader in READERS.items():
        root = reader.root(home)
        found = copied = 0
        for source in sorted({f for p in reader.PATTERNS for f in root.glob(p)}) if root.is_dir() else []:
            if not source.is_file() or (session and session not in str(source.relative_to(root))):
                continue
            is_log = source.suffix == ".jsonl"
            found += is_log
            target, now = raw / agent / source.relative_to(root), source.stat()
            if target.exists():
                before = target.stat()
                if before.st_size == now.st_size and int(before.st_mtime) == int(now.st_mtime):
                    continue
                if is_log and now.st_size < before.st_size:
                    target.rename(target.with_name(f"{target.stem}.kept-{int(before.st_mtime)}{target.suffix}"))
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(target.name + ".part")
            shutil.copy2(source, part)
            part.replace(target)
            copied += is_log
        total += found
        lines.append(f"{agent:12} {found:5} logs, {copied} new or changed" if root.is_dir() else f"{agent:12} no logs ({root} is not there)")
    return lines, total
