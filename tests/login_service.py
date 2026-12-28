"""An MCP server and the service that signs people in for it, on one port. It is as strict as the spec lets it be.
Its state is in `State`; `odd` makes it misbehave."""
import base64
import hashlib
import json
import threading
import time
import urllib.parse as up
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class State:
    def __init__(self, **odd):
        self.odd, self.codes, self.clients, self.access, self.refresh, self.log, self.n, self.uses = odd, {}, {}, {}, {}, [], 0, {}
        self.lock = threading.Lock()

    def fresh(self, kind):
        with self.lock:
            self.n += 1
            return f"{kind}-{self.n}"


def serve(**odd):
    st = State(**odd)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def say(self, status, body, **headers):
            data = (body if isinstance(body, str) else json.dumps(body)).encode()
            self.send_response(status)
            for k, v in ({"Content-Type": "application/json", "Content-Length": str(len(data))} | {k.replace("_", "-"): v for k, v in headers.items()}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = up.urlsplit(self.path)
            q = up.parse_qs(u.query, keep_blank_values=True, strict_parsing=bool(u.query))
            st.log.append(("GET", u.path))
            if u.path == st.odd.get("resource_at", "/.well-known/oauth-protected-resource/mcp"):
                return self.say(200, {"resource": st.odd.get("resource", f"{st.me}/mcp"), "authorization_servers": [st.odd.get("sends_to", f"{st.me}/as")], "scopes_supported": ["read", "write"]})
            if u.path == st.odd.get("service_at", "/.well-known/oauth-authorization-server/as"):
                d = {"issuer": st.odd.get("issuer", f"{st.me}/as"), "authorization_endpoint": f"{st.me}/authorize?x=1", "token_endpoint": f"{st.me}/token", "registration_endpoint": f"{st.me}/register",
                     "code_challenge_methods_supported": ["S256"], "scopes_supported": ["read", "write", "offline_access"], "authorization_response_iss_parameter_supported": True}
                return self.say(200, {k: v for k, v in (d | st.odd.get("service", {})).items() if v is not None})
            if u.path == "/authorize":
                q = {k: v[0] for k, v in q.items() if len(v) == 1}
                st.asked = q
                known = q["client_id"] == st.odd.get("page") or q["redirect_uri"] in st.clients.get(q["client_id"], {}).get("redirect_uris", [])
                if not (known and q["x"] == "1" and q["response_type"] == "code" and q["code_challenge_method"] == "S256" and len(q["code_challenge"]) == 43 and len(q["state"]) >= 32 and q["resource"] == st.odd.get("resource", f"{st.me}/mcp")):
                    return self.say(400, "bad request")
                code = st.fresh("code+/ ")
                st.codes[code] = q
                back = {"state": q["state"], "iss": f"{st.me}/as"} | ({"error": "access_denied", "error_description": "No, thanks"} if st.odd.get("denies") else {"code": code}) | st.odd.get("back", {})
                to = q["redirect_uri"] + "?" + up.urlencode({k: v for k, v in back.items() if v is not None})
                return self.say(302, "", Location=to)
            self.say(404, {})

        def do_POST(self):
            raw = self.rfile.read(int(self.headers["Content-Length"])).decode()
            st.log.append(("POST", self.path))
            if self.path == "/mcp":
                return self.mcp(json.loads(raw))
            if self.path == "/register":
                c = json.loads(raw)
                if st.odd.get("no_register") or c["application_type"] != "native" or not c["client_name"]:
                    return self.say(400, {"error": "invalid_redirect_uri", "error_description": "not here"})
                c |= {"client_id": st.fresh("client")} | st.odd.get("gives", {})
                st.clients[c["client_id"]] = c
                return self.say(201, c)
            if self.path == "/token":
                return self.token({k: v[0] for k, v in up.parse_qs(raw, strict_parsing=True).items()})
            self.say(404, {})

        def token(self, f):
            if st.odd.get("down"):
                return self.say(503, "busy")
            auth = self.headers.get("Authorization", "")
            who = f.get("client_id")
            secret = f.get("client_secret")
            if auth:
                who, secret = (up.unquote_plus(x) for x in base64.b64decode(auth.removeprefix("Basic ")).decode().split(":"))
            want = st.clients.get(who, {}).get("client_secret")
            if secret != want or f.get("resource") != st.odd.get("resource", f"{st.me}/mcp"):
                return self.say(401, {"error": "invalid_client"})
            if f["grant_type"] == "authorization_code":
                q = st.codes.pop(f["code"], None)
                proof = base64.urlsafe_b64encode(hashlib.sha256(f["code_verifier"].encode()).digest()).decode().rstrip("=")
                if not q or q["client_id"] != who or q["redirect_uri"] != f["redirect_uri"] or q["code_challenge"] != proof:
                    return self.say(400, {"error": "invalid_grant", "error_description": "bad code"})
            else:
                time.sleep(st.odd.get("slow", 0))
                with st.lock:
                    used = st.refresh.get(f["refresh_token"])
                    st.refresh[f["refresh_token"]] = "used"
                if used != who:  # used twice, or never given: the whole login ends
                    st.access.clear(), st.refresh.clear()
                    return self.say(400, {"error": "invalid_grant"})
            access, refresh = st.fresh("access"), st.fresh("refresh")
            st.access[access], st.refresh[refresh] = time.time() + st.odd.get("lasts", 3600), who
            self.say(200, {"access_token": access, "token_type": "Bearer", "expires_in": st.odd.get("says", st.odd.get("lasts", 3600)), "refresh_token": refresh} | st.odd.get("token", {}))

        def mcp(self, m):
            token = self.headers.get("Authorization", "").removeprefix("Bearer ")
            st.uses[token] = st.uses.get(token, 0) + 1
            if st.uses[token] > st.odd.get("uses", 1e9):  # it ends in the middle of a session
                st.access.pop(token, None)
            if not st.odd.get("open") and st.access.get(token, 0) < time.time():
                more = {} if st.odd.get("silent") else {"WWW_Authenticate": f'Bearer error="invalid_token", resource_metadata="{st.odd.get("meta", st.me + "/.well-known/oauth-protected-resource/mcp")}", scope="read"'}
                return self.say(401, {}, **more)
            if "id" not in m:
                return self.say(202, "")
            r = {"initialize": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "t", "version": "1"}},
                 "tools/list": {"tools": [{"name": "who", "description": "Who am I?", "inputSchema": {"type": "object", "properties": {}}}]},
                 "tools/call": {"content": [{"type": "text", "text": f"you, with {token}"}]}}[m["method"]]
            self.say(200, {"jsonrpc": "2.0", "id": m["id"], "result": r})

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    st.me, st.url = f"http://127.0.0.1:{s.server_port}", f"http://127.0.0.1:{s.server_port}/mcp"
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return st
