"""A small MCP server for test_mcp.py."""
import json
import os
import sys

PAGE = {"uri": "ui://t/clock.html", "mimeType": "text/html;profile=mcp-app", "text": "<p>clock</p>"}
names = sys.argv[1].split(",")
calls = 0
while line := sys.stdin.readline():
    m = json.loads(line)
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        r = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "t", "version": "1"}}
    elif m["method"] == "tools/list":
        r = {"tools": [{"name": n, "description": f"Does {n}", "inputSchema": {"type": "object", "properties": {"x": {"type": "string"}}}, **({"_meta": {"ui": {"resourceUri": PAGE["uri"]}}} if n == "clock" else {})} for n in names]}
    elif m["method"] == "resources/read":
        r = {"contents": [PAGE] if names != ["clock", "gone"] else []}
    else:
        calls += 1
        if m["params"]["name"] == "weather":
            text = {"id": "t", "component": "Text", "text": {"@path": "/town"}}, {"id": "d", "component": "Text", "text": {"@call": "formatString", "args": {"value": "${/degrees} degrees"}}}
            card = [{"version": "1.0", "createSurface": {"surfaceId": "w", "components": [{"id": "root", "component": "Column", "children": ["t", "d"]}, *text], "dataModel": {"town": "## Ulm", "degrees": 3}}}]
            r = {"content": [{"type": "text", "text": "It is cold."}, {"type": "resource", "resource": {"uri": "a2ui://w", "mimeType": "application/a2ui+json", "text": json.dumps(card)}}]}
            print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
            continue
        r = {"content": [{"type": "text", "text": f"{m['params']['name']} {m['params']['arguments'].get('x')} #{calls} key={'OPENAI_API_KEY' in os.environ}"}]}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
