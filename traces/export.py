"""Sends stored traces to an OpenTelemetry backend, as OTLP JSON over HTTP. The only module that uses the network."""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from . import VERSION, conventions as c

SPANS, BYTES = 500, 4_000_000  # the most in one request
RETRY = {408, 429, 502, 503, 504}  # the codes OTLP says to try again


def value(v):
    if isinstance(v, bool):
        return {"boolValue": v}
    if isinstance(v, int):
        return {"intValue": str(v)}
    if isinstance(v, float):
        return {"doubleValue": v}
    if isinstance(v, list):
        return {"arrayValue": {"values": [value(x) for x in v]}}
    return {"stringValue": str(v)}


def attributes(pairs):
    return [{"key": k, "value": value(v)} for k, v in pairs.items()]


def otlp_span(row, content):
    pairs = json.loads(row["attributes"])
    if content:
        pairs.update(json.loads(row["content"]))
    span = {"traceId": row["trace_id"], "spanId": row["span_id"], "name": row["name"], "kind": row["kind"],
            "startTimeUnixNano": str(row["start"]), "endTimeUnixNano": str(row["end"]), "attributes": attributes(pairs)}
    if row["parent_id"]:
        span["parentSpanId"] = row["parent_id"]
    if row["status"]:
        span["status"] = {"code": row["status"]}
    return span


def requests(rows, content):
    """Bodies of at most SPANS spans and about BYTES bytes, each for one agent."""
    batch, size, agent = [], 0, None

    def body():
        return json.dumps({"resourceSpans": [{
            "resource": {"attributes": attributes({"service.name": agent})},
            "scopeSpans": [{"scope": {"name": "agent-harness.traces", "version": VERSION}, "schemaUrl": c.SCHEMA_URL, "spans": batch}],
        }]}, ensure_ascii=False).encode()

    for row in rows:
        span = otlp_span(row, content)
        weight = len(json.dumps(span, ensure_ascii=False).encode())
        if batch and (row["agent"] != agent or len(batch) >= SPANS or size + weight > BYTES):
            yield len(batch), body()
            batch, size = [], 0
        agent = row["agent"]
        batch.append(span)
        size += weight
    if batch:
        yield len(batch), body()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirected POST would arrive somewhere else, or empty. Report it instead."""
    def redirect_request(self, *args):
        return None


def headers():
    """OTEL_EXPORTER_OTLP_HEADERS, "name=value,name=value", as every OpenTelemetry exporter reads it.
    From the environment only, so that a key never lands in the shell's history."""
    pairs = (p.partition("=") for p in os.environ.get("OTEL_EXPORTER_OTLP_HEADERS", "").split(",") if "=" in p)
    return {k.strip(): urllib.parse.unquote(v.strip()) for k, _, v in pairs}


def export(rows, endpoint, content=False, wait=1.0):
    """Send the rows. Returns (sent, rejected, what the backend said). Raises SystemExit when it can't."""
    url = urllib.parse.urlsplit(endpoint)
    if url.scheme not in ("http", "https") or not url.netloc:
        raise SystemExit(f"not an http address: {endpoint}")
    if not url.path.endswith("/v1/traces"):
        endpoint = urllib.parse.urlunsplit(url._replace(path=url.path.rstrip("/") + "/v1/traces"))
    opener = urllib.request.build_opener(NoRedirect)
    sent = rejected = 0
    said = []
    for count, body in requests(rows, content):
        for attempt in range(5):
            request = urllib.request.Request(endpoint, body, {**headers(), "Content-Type": "application/json"}, method="POST")
            try:
                with opener.open(request, timeout=30) as response:
                    answer = response.read()
                break
            except urllib.error.HTTPError as e:
                if e.code not in RETRY or attempt == 4:
                    raise SystemExit(f"{endpoint} answered {e.code} after {sent} spans: {e.read(300).decode(errors='replace')}")
                after = e.headers.get("Retry-After", "")
                time.sleep(min(int(after), 60) if after.isdigit() else wait * 2 ** attempt)
            except OSError as e:
                raise SystemExit(f"could not reach {endpoint} after {sent} spans: {getattr(e, 'reason', e)}")
        try:
            partial = json.loads(answer or b"{}").get("partialSuccess") or {}
        except (ValueError, AttributeError):
            partial = {}
        refused = int(partial.get("rejectedSpans") or 0)
        if partial.get("errorMessage"):
            said.append(partial["errorMessage"])
        sent, rejected = sent + count - refused, rejected + refused
    return sent, rejected, said
