"""The OpenTelemetry names of what this library stores. No other module spells one.

They follow the GenAI semantic conventions, release v0.1.0:
https://github.com/open-telemetry/semantic-conventions-genai/tree/v0.1.0
Everything in that release is marked Development, so a later one may rename things. Then change this file
and run `traces build`: the store is made again from the logs.
"""
import json

RELEASE = "v0.1.0"
SCHEMA_URL = "https://opentelemetry.io/schemas/semconv-genai-dev/0.1.0-dev"  # as that release's manifest names itself

INTERNAL, CLIENT = 1, 3  # span kinds
UNSET, ERROR = 0, 2  # status codes

OPERATION = "gen_ai.operation.name"
RUN, CHAT, TOOL = "invoke_agent", "chat", "execute_tool"  # its values
AGENT_NAME = "gen_ai.agent.name"
CONVERSATION = "gen_ai.conversation.id"
PROVIDER = "gen_ai.provider.name"
MODEL = "gen_ai.request.model"
RESPONSE_MODEL = "gen_ai.response.model"
RESPONSE_ID = "gen_ai.response.id"
FINISH = "gen_ai.response.finish_reasons"
INPUT = "gen_ai.usage.input_tokens"
CACHE_READ = "gen_ai.usage.cache_read.input_tokens"
CACHE_WRITE = "gen_ai.usage.cache_write.input_tokens"
OUTPUT = "gen_ai.usage.output_tokens"
REASONING = "gen_ai.usage.reasoning.output_tokens"
TOOL_NAME = "gen_ai.tool.name"
TOOL_CALL = "gen_ai.tool.call.id"
ERROR_TYPE = "error.type"

# What the agents were told and what they answered. Stored apart, and exported only when asked for.
INPUT_MESSAGES = "gen_ai.input.messages"
OUTPUT_MESSAGES = "gen_ai.output.messages"
ARGUMENTS = "gen_ai.tool.call.arguments"
RESULT = "gen_ai.tool.call.result"

# This library's own, for what the conventions have no name for.
RELEASE_USED = "agent_traces.conventions"
COST = "agent_traces.cost_usd"
ESTIMATED = "agent_traces.start_estimated"
UNFINISHED = "agent_traces.unfinished"
PURPOSE = "agent_traces.purpose"
CWD = "agent_traces.cwd"
BRANCH = "agent_traces.branch"
SUBAGENT = "agent_traces.subagent"


def _keep(pairs):
    return {name: value for name, value in pairs if value is not None}


def _json(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def run_span(session, run):
    name = session.subagent or session.agent
    return dict(
        name=f"{RUN} {name}", kind=INTERNAL, status=UNSET, start=run.start,
        attributes=_keep([(OPERATION, RUN), (AGENT_NAME, name), (CONVERSATION, session.id), (RELEASE_USED, RELEASE),
                          (SUBAGENT, True if session.subagent else None)]),
        content=_keep([(INPUT_MESSAGES, json.dumps(
            [{"role": "user", "parts": [{"type": "text", "content": run.prompt}]}], ensure_ascii=False)),
            (CWD, session.cwd), (BRANCH, session.branch)]))


def response_span(session, r):
    parts = [{"type": "text", "content": r.text}] if r.text else []
    parts += [{"type": "tool_call", **c} for c in r.calls]
    return dict(
        name=f"{CHAT} {r.model}" if r.model else CHAT, kind=CLIENT, status=ERROR if r.error else UNSET,
        start=r.start, end=r.end,
        attributes=_keep([
            (OPERATION, CHAT), (PROVIDER, r.provider or "unknown"), (MODEL, r.model), (RESPONSE_MODEL, r.model),
            (RESPONSE_ID, r.id), (CONVERSATION, session.id), (FINISH, [r.finish] if r.finish else None),
            (INPUT, r.input), (CACHE_READ, r.cache_read or None), (CACHE_WRITE, r.cache_write or None),
            (OUTPUT, r.output), (REASONING, r.reasoning or None), (ERROR_TYPE, r.error), (COST, r.cost),
            (PURPOSE, r.purpose), (ESTIMATED, r.start_estimated or None)]),
        content=_keep([(OUTPUT_MESSAGES, json.dumps(
            [{"role": "assistant", "parts": parts, "finish_reason": r.finish or ""}], ensure_ascii=False) if parts else None)]))


def call_span(session, c, last):
    done = c.end is not None
    return dict(
        name=f"{TOOL} {c.name}", kind=INTERNAL, status=ERROR if c.failed else UNSET, start=c.start, end=c.end if done else last,
        attributes=_keep([
            (OPERATION, TOOL), (TOOL_NAME, c.name), (TOOL_CALL, c.key), (CONVERSATION, session.id),
            (ERROR_TYPE, "tool_error" if c.failed else None), (UNFINISHED, None if done else True)]),
        content=_keep([(ARGUMENTS, _json(c.arguments) if c.arguments is not None else None), (RESULT, c.result)]))
