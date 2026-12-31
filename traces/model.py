"""What a reader takes from a log, in this library's own terms. `conventions.py` gives these their OpenTelemetry names."""
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def nanos(value) -> Optional[int]:
    """Any time the agents write (ISO text, seconds or milliseconds), in nanoseconds since 1970, or None."""
    if value in (None, "") or isinstance(value, bool):
        return None
    try:
        if isinstance(value, (int, float)):
            return round(value * 1000 if value > 1e11 else value * 1_000_000) * 1000
        text = re.sub(r"(\.\d{6})\d+", r"\1", str(value).replace("Z", "+00:00"))
        text = re.sub(r"\.(\d{1,5})(?=[+-]|$)", lambda m: "." + m[1].ljust(6, "0"), text)
        moment = datetime.fromisoformat(text)
        moment = moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
        return (moment - EPOCH) // timedelta(microseconds=1) * 1000
    except (ValueError, OverflowError):
        return None


@dataclass
class Response:
    """One answer of the model."""
    key: str
    start: Optional[int]
    end: Optional[int]
    id: Optional[str] = None  # the provider's, where the log has it
    model: Optional[str] = None
    provider: Optional[str] = None
    input: Optional[int] = None  # cached tokens included, whatever the log does
    cache_read: Optional[int] = None
    cache_write: Optional[int] = None
    output: Optional[int] = None  # reasoning included
    reasoning: Optional[int] = None
    cost: Optional[float] = None
    finish: Optional[str] = None
    error: Optional[str] = None
    text: str = ""
    calls: List[dict] = field(default_factory=list)  # {id, name, arguments} asked for in this answer
    start_estimated: bool = True
    purpose: Optional[str] = None  # set when it isn't part of the work itself, such as a compaction


@dataclass
class Call:
    """One tool call."""
    key: str
    name: str
    start: Optional[int]
    arguments: object = None
    end: Optional[int] = None  # None until its result is read
    result: Optional[str] = None
    failed: bool = False


@dataclass
class Run:
    """What an agent did about one prompt."""
    key: str  # the prompt's own ID in the log. It has to survive the log being copied into a fork.
    start: Optional[int]
    prompt: str = ""
    typed: bool = True  # False for what the agent's program wrote in the operator's place
    responses: Dict[str, Response] = field(default_factory=dict)
    calls: Dict[str, Call] = field(default_factory=dict)


@dataclass
class Session:
    agent: str
    id: str
    path: str
    began: Optional[int] = None  # the first time in the file, which in a fork is later than the copied entries
    cwd: Optional[str] = None
    branch: Optional[str] = None
    subagent: Optional[str] = None  # its kind, if this is a subagent's log
    parent_call: Optional[str] = None  # the tool call that started it
    parent_session: Optional[str] = None
    children: Dict[str, str] = field(default_factory=dict)  # session ID of a subagent -> the call that started it
    runs: Dict[str, Run] = field(default_factory=dict)
    known: int = 0  # records of a kind the reader knows

    def __post_init__(self):
        self.run: Optional[Run] = None
        self.cursor: Optional[int] = None  # when the last step ended
        self.open: Dict[str, Call] = {}

    def begin(self, key, ts, prompt, typed=True):
        self.run = self.runs.setdefault(key, Run(key, ts, prompt, typed))
        self.cursor = ts or self.cursor

    def respond(self, key, ts, start=None, **values) -> Response:
        """A response, or more of one that the log spreads over several records."""
        run = self.run
        r = run.responses.get(key)
        if r is None:
            exact = start is not None and ts is not None and start <= ts
            r = run.responses[key] = Response(key, start if exact else self.cursor or ts, ts, start_estimated=not exact)
        r.end = max(filter(None, (r.end, ts)), default=None)
        for name, value in values.items():
            if value is not None:
                setattr(r, name, value)
        self.cursor = ts or self.cursor
        return r

    def call(self, response, key, name, ts, arguments):
        unique, n = key, 2
        while unique in self.run.calls:
            unique, n = f"{key}#{n}", n + 1
        call = self.run.calls[unique] = self.open[key] = Call(unique, name or "unknown", ts, arguments)
        response.calls.append({"id": key, "name": call.name, "arguments": arguments})

    def result(self, key, ts, text, failed, seconds=None):
        call = self.open.pop(key, None)
        if call is None:
            return
        call.end, call.result, call.failed = ts or call.start, text, bool(failed)
        if seconds is not None and ts:
            call.start = max(call.start or 0, ts - round(seconds * 1000) * 1_000_000)
        self.cursor = max(filter(None, (self.cursor, ts)), default=None)

    def finish(self):
        """Drop what looked like a prompt, wasn't typed as one, and got no answer."""
        self.runs = {k: r for k, r in self.runs.items() if r.typed or r.responses or r.calls}


def plain(content) -> str:
    """The text of a message's content, whichever way the agent nests it."""
    if content is None or isinstance(content, str):
        return content or ""
    if isinstance(content, list):
        return "\n".join(filter(None, map(plain, content)))
    if isinstance(content, dict):
        for key in ("text", "content", "output"):
            if key in content:
                return plain(content[key])
        return ""
    return str(content)
