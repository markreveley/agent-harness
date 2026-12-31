"""One reader for each agent. The logs' forms are the agents' own business and change without notice, so each
reader stands alone, skips what it doesn't know, and one that fails stops nothing but its own log."""
from . import agy, claude_code, codex, pi

READERS = {"claude-code": claude_code, "codex": codex, "pi": pi, "agy": agy}
