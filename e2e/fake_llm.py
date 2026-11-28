"""A stand-in for an OpenAI-compatible chat API, for end-to-end tests only.

The app talks to it through its real DeepSeek client code (openai SDK, JSON mode), so the whole AI path
runs without an API key. Replies are deterministic and shaped by the system prompt:
- planner: a small plan built from the column profile
- ask: adds a donut or bar for a column named in the request, or answers "cannot"
- summary: one correct bullet, one with an invented figure (to prove the number-check drops or
  regenerates it), and on the retry a correct replacement

Usage:  python fake_llm.py [port] [host]   (host defaults to 127.0.0.1)
"""

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def plan(user: str) -> dict:
    profile = json.loads(user.split("Column profile (JSON):\n", 1)[1].rsplit("\n\nPlan the dashboard.", 1)[0])
    cols = profile["columns"]
    nums = [c["name"] for c in cols if c["type"] == "number"]
    dates = [c["name"] for c in cols if c["type"] == "date"]
    cats = sorted([c for c in cols if c["type"] == "category"], key=lambda c: c["distinct"])
    measure = {"column": nums[0], "agg": "mean" if re.search("hour|rate|score", nums[0]) else "sum"} if nums else {"agg": "count"}
    blocks = [{"type": "kpi_row", "kpis": ["total", "average", "latest", "change"]}]
    if dates:
        blocks.append({"type": "trend", "date": dates[0], "size": "full", "question": "Is it going up or down?"})
    if cats:
        blocks.append({"type": "bar", "category": cats[-1]["name"], "size": "half", "question": "Which group leads?"})
        blocks.append({"type": "performers", "category": cats[0]["name"], "size": "half", "question": "Who leads and who lags?"})
    if dates:
        blocks.append({"type": "heatmap", "rows": dates[0], "mode": "weekday_week", "size": "full", "question": "Which days are busiest?"})
    return {"title": "", "measure": measure, "date": dates[0] if dates else None,
            "filters": [c["name"] for c in cats[:3]], "blocks": blocks}


def ask(user: str) -> dict:
    request = user.split("<<<", 1)[1].rsplit(">>>", 1)[0].lower()
    profile = json.loads(user.split("Column profile (JSON):\n", 1)[1].split("\n\nCurrent blocks", 1)[0])
    if "customer" in request:
        return {"action": "cannot", "message": "This file has no column about customers."}
    cats = [c["name"] for c in profile["columns"] if c["type"] == "category"]
    hit = next((c for c in cats if c.lower() in request), cats[0] if cats else None)
    if not hit:
        return {"action": "cannot", "message": "This file has no categories to break the numbers down by."}
    kind = "donut" if "donut" in request else "bar"
    return {"action": "add", "blocks": [{"type": kind, "category": hit, "size": "half", "question": f"How does {hit} split up?"}]}


def summary(user: str) -> dict:
    facts = json.loads(user.split("Facts (JSON):\n", 1)[1].split("\n\nThese bullets failed", 1)[0])
    by = {f["id"]: f for f in facts}
    if "failed the number check" in user:
        f = next((f for f in facts if f["id"].endswith(".peak")), facts[0])
        return {"bullets": [{"text": f"The highest period was {f['names'][0] if f['names'] else 'the peak'}, at {f['value']}.", "fact_ids": [f["id"]]}]}
    bullets = []
    if "kpi.latest" in by and "kpi.change_pct" in by:
        latest, ch = by["kpi.latest"], by["kpi.change_pct"]
        word = "down" if ch["value"].startswith(("−", "-")) else "up"
        bullets.append({"text": f"The latest figure was {latest['value']} in {latest['names'][0]}, {word} {ch['value'].lstrip('+−-')} on {ch['names'][1]}.",
                        "fact_ids": ["kpi.latest", "kpi.change_pct"]})
    bullets.append({"text": "Everything rose 99% this year.", "fact_ids": []})   # invented: must not reach the page
    if "kpi.total" in by:
        bullets.append({"text": f"In total it came to {by['kpi.total']['value']}.", "fact_ids": ["kpi.total"]})
    return {"bullets": bullets}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
        msgs = body.get("messages", [])
        system = next((m["content"] for m in msgs if m["role"] == "system"), "")
        user = next((m["content"] for m in msgs if m["role"] == "user"), "")
        if "You design dashboards" in system:
            reply = plan(user)
        elif "You adjust a dashboard" in system:
            reply = ask(user)
        else:
            reply = summary(user)
        out = {"id": "fake", "object": "chat.completion", "created": 0, "model": body.get("model", "fake"),
               "choices": [{"index": 0, "message": {"role": "assistant", "content": json.dumps(reply)}, "finish_reason": "stop"}],
               "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18555
    host = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
    ThreadingHTTPServer((host, port), Handler).serve_forever()
