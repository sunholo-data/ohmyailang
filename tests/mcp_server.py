"""A small MCP server for test_mcp.py."""
import json
import os
import sys

names = sys.argv[1].split(",")
calls = 0
while line := sys.stdin.readline():
    m = json.loads(line)
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        r = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "t", "version": "1"}}
    elif m["method"] == "tools/list":
        r = {"tools": [{"name": n, "description": f"Does {n}", "inputSchema": {"type": "object", "properties": {"x": {"type": "string"}}}} for n in names]}
    else:
        calls += 1
        r = {"content": [{"type": "text", "text": f"{m['params']['name']} {m['params']['arguments'].get('x')} #{calls} env={''.join(os.environ.get(n, '') for n in ('OPENAI_API_KEY', 'DB_PASSWORD', 'MY_OWN'))}"}]}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
