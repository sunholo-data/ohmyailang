"""A scripted model: an OpenAI-compatible server that AILANG's Ollama client talks to. Costs nothing.

The script is a list with one entry per model turn:
  {"tools": [["read", {"path": "a"}], ...]}   tool calls; {"say": "text"} an answer without any
  A function in place of the list gets each request and returns the reply, for when several come at once.
  "pace": 1 sends the reply in pieces, that many seconds apart, and counts them in stub.sent
  "in": 5000 is the input tokens it reports, 100 if left out
  "status": 503 fails that request, and "why" is the message; "delay": 5 waits first; "finish": "length" cuts the reply off
"""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


SLOW = float(os.environ.get("OMA_SLOW", "1"))


def limit(seconds):
    """How long to wait before giving up, or how long something lasts that must be seen going on. OMA_SLOW=3 is for a machine that takes three times as long."""
    return seconds * SLOW


def responses(turn, i):
    """The same script as OpenAI's Responses API streams it."""
    out = [{"type": "reasoning", "id": f"rs_{i}", "encrypted_content": f"secret-{i}", "summary": []}]
    if turn.get("say"):
        out.append({"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": turn["say"]}]})
    out += [{"type": "function_call", "call_id": f"call_{i}_{k}", "name": n, "arguments": json.dumps(a)} for k, (n, a) in enumerate(turn.get("tools", []))]
    usage = {"input_tokens": turn.get("in", 100), "input_tokens_details": {"cached_tokens": 60}, "output_tokens": 10, "output_tokens_details": {"reasoning_tokens": 4}}
    calls = [e for k, (n, a) in enumerate(turn.get("tools", [])) for e in
             [{"type": "response.output_item.added", "output_index": k + 1, "item": {"type": "function_call", "name": n}}]
             + [{"type": "response.function_call_arguments.delta", "output_index": k + 1, "delta": p} for p in json.dumps(a).replace("\\n", "\\n\0").split("\0")]]
    last = {"type": "response." + turn.get("end", "completed"), "response": {"output": out, "usage": usage, "error": turn.get("error")}}
    events = [{"type": "response.created"}] + [{"type": "response.output_text.delta", "delta": p} for p in turn.get("say", "").splitlines(True)] + calls + ([] if turn.get("end") == "nothing" else [last])
    return [f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode() for e in events]


def claude(turn, i):
    """The same script as Claude's Messages API streams it."""
    def block(n, start, *deltas):
        return [{"type": "content_block_start", "index": n, "content_block": start}] + [{"type": "content_block_delta", "index": n, "delta": d} for d in deltas] + [{"type": "content_block_stop", "index": n}]

    tools = turn.get("tools", [])
    events = [{"type": "message_start", "message": {"usage": {"input_tokens": 1}}}]
    events += block(0, {"type": "thinking", "thinking": "", "signature": ""}, {"type": "signature_delta", "signature": f"secret-{i}"})
    if turn.get("say"):
        events += block(1, {"type": "text", "text": ""}, *({"type": "text_delta", "text": p} for p in turn["say"].splitlines(True)))
    for k, (n, a) in enumerate(tools):
        events += block(k + 2, {"type": "tool_use", "id": f"toolu_{i}_{k}", "name": n, "input": {}}, *({"type": "input_json_delta", "partial_json": p} for p in json.dumps(a).replace("\\n", "\\n\0").split("\0")))
    usage = {"input_tokens": turn.get("in", 100) - 60, "cache_read_input_tokens": 60, "output_tokens": 10, "output_tokens_details": {"thinking_tokens": 4}}
    if turn.get("end") == "failed":
        events.append({"type": "error", "error": {"type": "api_error" if turn["error"]["code"] == "server_error" else "invalid_request_error", "message": f"{turn['error']['code']}: {turn['error']['message']}"}})
    elif turn.get("end") != "nothing":
        stop = "max_tokens" if turn.get("end") == "incomplete" else "tool_use" if tools else "end_turn"
        events += [{"type": "message_delta", "delta": {"stop_reason": stop}, "usage": usage}, {"type": "message_stop"}]
    return [f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode() for e in events]


def gemini(turn, i):
    """The same script as Gemini's Interactions API streams it."""
    steps = [({"type": "thought"}, [{"type": "thought_signature", "signature": f"secret-{i}"}])]
    if turn.get("say"):
        steps.append(({"type": "model_output"}, [{"type": "text", "text": p} for p in turn["say"].splitlines(True)]))
    for k, (n, a) in enumerate(turn.get("tools", [])):
        steps.append(({"type": "function_call", "id": f"fc_{i}_{k}", "name": n, "arguments": {}}, [{"type": "arguments_delta", "arguments": p} for p in json.dumps(a).replace("\\n", "\\n\0").split("\0")]))
    events = [{"event_type": "interaction.created", "interaction": {"status": "in_progress"}}]
    for n, (start, deltas) in enumerate(steps):
        events += [{"event_type": "step.start", "index": n, "step": start}] + [{"event_type": "step.delta", "index": n, "delta": d} for d in deltas] + [{"event_type": "step.stop", "index": n}]
    usage = {"total_input_tokens": turn.get("in", 100), "total_cached_tokens": 60, "total_output_tokens": 6, "total_thought_tokens": 4}
    if turn.get("end") == "failed":
        events.append({"event_type": "error", "error": {"code": "api_error" if turn["error"]["code"] == "server_error" else "invalid_request", "message": f"{turn['error']['code']}: {turn['error']['message']}"}})
    elif turn.get("end") != "nothing":
        status = "incomplete" if turn.get("end") == "incomplete" else "requires_action" if turn.get("tools") else "completed"
        events.append({"event_type": "interaction.completed", "interaction": {"status": status, "usage": usage}})
    return [f"event: {e['event_type']}\ndata: {json.dumps(e)}\n\n".encode() for e in events] + [b"event: done\ndata: [DONE]\n\n"]


class Stub:
    def __init__(self, script):
        self.script, self.seen, self.keys, self.sent, lock = script, [], [], 0, threading.Lock()
        self.size, self.asked = None, []  # the answer of /api/show, and who was asked about
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):  # the client's health check
                self.answer(200, "application/json", b'{"models":[]}')

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/api/show":  # what Ollama says about a model
                    stub.asked.append(body["model"])
                    return self.answer(200 if stub.size else 404, "application/json", json.dumps(stub.size or {"error": "no such model"}).encode())
                with lock:
                    i = len(stub.seen)
                    stub.seen.append(body)
                    stub.keys.append(self.headers["x-api-key"])
                turn = stub.script(body) if callable(stub.script) else stub.script[i] if i < len(stub.script) else {"say": "(script over)"}
                time.sleep(limit(turn.get("delay", 0)))
                status = turn.get("status", 200)
                if status != 200:
                    return self.answer(status, "application/json", json.dumps({"error": {"message": turn.get("why", "synthetic outage")}}).encode())
                if self.path.endswith("/responses"):
                    return self.answer(200, "text/event-stream", responses(turn, i), turn.get("pace", 0))
                if self.path == "/v1/messages":
                    assert self.headers["x-api-key"]
                    return self.answer(200, "text/event-stream", claude(turn, i), turn.get("pace", 0))
                if self.path == "/v1beta/interactions":
                    assert self.headers["x-goog-api-key"] and body["store"] is False
                    return self.answer(200, "text/event-stream", gemini(turn, i), turn.get("pace", 0))
                if self.path == "/v1/projects/p/locations/global/interactions":
                    assert self.headers["Authorization"] == "Bearer sk-test" and not self.headers["x-goog-api-key"] and body["store"] is False and body["model"].startswith("gemini-")
                    return self.answer(200, "text/event-stream", gemini(turn, i), turn.get("pace", 0))
                if self.path == "/api/chat":  # Ollama's own way, which AILANG uses when there are no tools
                    last = {"model": "stub", "message": {"role": "assistant", "content": turn.get("say", "")}, "done": True, "done_reason": "stop", "prompt_eval_count": turn.get("in", 100), "eval_count": 10}
                    return self.answer(200, "application/x-ndjson", json.dumps(last).encode() + b"\n")
                calls = [{"index": k, "id": f"call_{i}_{k}", "type": "function",
                          "function": {"name": n, "arguments": a if isinstance(a, str) else json.dumps(a)}}
                         for k, (n, a) in enumerate(turn.get("tools", []))]
                finish = turn.get("finish", "tool_calls" if calls else "stop")
                usage = {"prompt_tokens": turn.get("in", 100), "completion_tokens": 10, "total_tokens": turn.get("in", 100) + 10, "completion_tokens_details": {"reasoning_tokens": 4}}
                message = {"role": "assistant", "content": turn.get("say", "")}
                if calls:
                    message["tool_calls"] = calls
                key, kind = ("delta", "text/event-stream") if body.get("stream") else ("message", "application/json")
                reply = {"id": "x", "model": "stub", "choices": [{"index": 0, key: message, "finish_reason": finish}], "usage": usage}
                out = json.dumps(reply).encode()
                self.answer(200, kind, b"data: " + out + b"\n\ndata: [DONE]\n\n" if body.get("stream") else out)

            def answer(self, status, kind, out, pace=0):
                out = out if isinstance(out, list) else [out]
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", kind)
                    self.send_header("Content-Length", str(sum(map(len, out))))
                    self.end_headers()
                    for part in out:
                        self.wfile.write(part)
                        self.wfile.flush()
                        stub.sent += 1
                        time.sleep(pace)
                except OSError:
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
