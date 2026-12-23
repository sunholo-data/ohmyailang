"""A scripted model: an OpenAI-compatible server that AILANG's Ollama client talks to. Costs nothing.

The script is a list with one entry per model turn:
  {"tools": [["read", {"path": "a"}], ...]}   tool calls; {"say": "text"} an answer without any
  "status": 503 fails that request; "delay": 5 waits first; "finish": "length" cuts the reply off
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def responses(turn, i):
    """The same script as OpenAI's Responses API streams it."""
    out = [{"type": "reasoning", "id": f"rs_{i}", "encrypted_content": f"secret-{i}", "summary": []}]
    if turn.get("say"):
        out.append({"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": turn["say"]}]})
    out += [{"type": "function_call", "call_id": f"call_{i}_{k}", "name": n, "arguments": json.dumps(a)} for k, (n, a) in enumerate(turn.get("tools", []))]
    usage = {"input_tokens": 100, "input_tokens_details": {"cached_tokens": 60}, "output_tokens": 10, "output_tokens_details": {"reasoning_tokens": 4}}
    last = {"type": "response." + turn.get("end", "completed"), "response": {"output": out, "usage": usage, "error": turn.get("error")}}
    events = [{"type": "response.created"}, {"type": "response.output_text.delta", "delta": turn.get("say", "")}] + ([] if turn.get("end") == "nothing" else [last])
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


class Stub:
    def __init__(self, script):
        self.script, self.seen, lock = script, [], threading.Lock()
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):  # the client's health check
                self.answer(200, "application/json", b'{"models":[]}')

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                with lock:
                    i = len(stub.seen)
                    stub.seen.append(body)
                turn = stub.script[i] if i < len(stub.script) else {"say": "(script over)"}
                time.sleep(turn.get("delay", 0))
                status = turn.get("status", 200)
                if status != 200:
                    return self.answer(status, "application/json", b'{"error":{"message":"synthetic outage"}}')
                if self.path.endswith("/responses"):
                    return self.answer(200, "text/event-stream", responses(turn, i))
                calls = [{"index": k, "id": f"call_{i}_{k}", "type": "function",
                          "function": {"name": n, "arguments": a if isinstance(a, str) else json.dumps(a)}}
                         for k, (n, a) in enumerate(turn.get("tools", []))]
                finish = turn.get("finish", "tool_calls" if calls else "stop")
                usage = {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110, "completion_tokens_details": {"reasoning_tokens": 4}}
                message = {"role": "assistant", "content": turn.get("say", "")}
                if calls:
                    message["tool_calls"] = calls
                key, kind = ("delta", "text/event-stream") if body.get("stream") else ("message", "application/json")
                reply = {"id": "x", "model": "stub", "choices": [{"index": 0, key: message, "finish_reason": finish}], "usage": usage}
                out = json.dumps(reply).encode()
                self.answer(200, kind, b"data: " + out + b"\n\ndata: [DONE]\n\n" if body.get("stream") else out)

            def answer(self, status, kind, out):
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", kind)
                    self.send_header("Content-Length", str(len(out)))
                    self.end_headers()
                    self.wfile.write(out)
                except OSError:
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
