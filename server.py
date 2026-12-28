#!/usr/bin/env python3
"""Local demo command center with an optional OpenAI-compatible agent provider."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).parent
DB_PATH = Path(os.environ.get("HOSPITAL_DB", ROOT / "command_center.db"))
AGENTS = [
    ("flow", "Patient Flow", "Coordinates admissions, transfers & discharge readiness", "#6b83ff"),
    ("capacity", "Capacity Planner", "Balances beds and unit-level demand", "#38c9a5"),
    ("staffing", "Staffing Coordinator", "Surfaces coverage gaps and safe redeployment options", "#f0b35d"),
    ("logistics", "Resource Logistics", "Tracks equipment and operational bottlenecks", "#bd8cff"),
]
DEMO_PATIENTS = [
    {"id": "DEMO-1042", "unit": "Emergency", "location": "ED Bay 08", "status": "Awaiting bed placement", "elapsed": "4h 12m"},
    {"id": "DEMO-1078", "unit": "North 4 · Medical", "location": "Room 412", "status": "Discharge steps in progress", "elapsed": "Since 8:10 AM"},
    {"id": "DEMO-1126", "unit": "Critical Care", "location": "Room 06", "status": "Unit transfer requested", "elapsed": "Since 9:35 AM"},
    {"id": "DEMO-1189", "unit": "South 3 · Surgical", "location": "Room 328", "status": "Environmental services requested", "elapsed": "Since 10:02 AM"},
    {"id": "DEMO-1204", "unit": "Emergency", "location": "ED Bay 14", "status": "Awaiting bed placement", "elapsed": "2h 06m"},
    {"id": "DEMO-1211", "unit": "Women & Infants", "location": "Room 217", "status": "Discharge steps in progress", "elapsed": "Since 10:45 AM"},
]


def connect():
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def initialize():
    with connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS recommendations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent TEXT NOT NULL,
                title TEXT NOT NULL,
                detail TEXT NOT NULL,
                impact TEXT NOT NULL,
                priority TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS agent_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent TEXT NOT NULL,
                status TEXT NOT NULL,
                summary TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        if db.execute("SELECT COUNT(*) FROM recommendations").fetchone()[0] == 0:
            now = datetime.now(timezone.utc).isoformat()
            seed = [
                ("flow", "Review 3 discharge-ready patients", "Three patients are marked discharge-ready; confirm transport and pending paperwork with the care teams.", "Potentially free 3 beds", "High"),
                ("capacity", "Open 2 flex beds on North 4", "North 4 has the highest incoming demand. Coordinate an environmental services turnover check before assigning flex beds.", "Reduce projected ED holds by 2", "High"),
                ("staffing", "Review evening shift coverage", "Two units show a projected evening coverage gap. Ask the house supervisor to review voluntary float availability.", "Support 2 units", "Medium"),
            ]
            db.executemany(
                "INSERT INTO recommendations(agent,title,detail,impact,priority,created_at) VALUES(?,?,?,?,?,?)",
                [(*row, now) for row in seed],
            )
        if db.execute("SELECT COUNT(*) FROM agent_runs").fetchone()[0] == 0:
            now = datetime.now(timezone.utc).isoformat()
            db.executemany(
                "INSERT INTO agent_runs(agent,status,summary,created_at) VALUES(?,?,?,?)",
                [(key, "ready", "Monitoring aggregate operational signals", now) for key, *_ in AGENTS],
            )


def make_recommendation(agent_key: str, context: dict) -> dict:
    agent = next((a for a in AGENTS if a[0] == agent_key), None)
    if not agent:
        raise ValueError("Unknown agent")
    fallback = {
        "flow": {
            "title": "Coordinate discharge-readiness huddle",
            "detail": f"There are {context['discharge_ready']} discharge-ready patients. Ask care teams to confirm transport and outstanding operational steps.",
            "impact": f"Potentially free {context['discharge_ready']} beds",
            "priority": "High" if context["discharge_ready"] >= 3 else "Medium",
        },
        "capacity": {
            "title": "Review flex capacity for incoming demand",
            "detail": f"Current occupancy is {context['occupancy']}%. Review unit-level flex capacity with the bed manager before assigning incoming patients.",
            "impact": "Improve placement readiness",
            "priority": "High" if context["occupancy"] >= 90 else "Medium",
        },
        "staffing": {
            "title": "Confirm next-shift coverage",
            "detail": "Review projected unit coverage with the house supervisor and use approved staffing channels for any voluntary redeployment.",
            "impact": "Support safe unit coverage",
            "priority": "Medium",
        },
        "logistics": {
            "title": "Check turnaround bottlenecks",
            "detail": "Ask environmental services and transport leads to review pending requests and flag delays to the operations coordinator.",
            "impact": "Reduce operational friction",
            "priority": "Low",
        },
    }[agent_key]

    api_key = os.environ.get("LLM_API_KEY")
    if not api_key:
        return fallback
    base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    system = (
        "You are an operational hospital command-center assistant. Use aggregate, de-identified "
        "operational metrics only. Do not make clinical decisions or recommend changing care. "
        "Return a JSON object with title, detail, impact, priority (High, Medium, or Low). "
        "Keep recommendations advisory, specific, and subject to human approval."
    )
    prompt = json.dumps({"agent_role": agent[1], "aggregate_metrics": context, "fallback_example": fallback})
    payload = json.dumps(
        {"model": model, "temperature": 0.2, "response_format": {"type": "json_object"},
         "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    ).encode()
    request = urllib.request.Request(
        f"{base_url}/chat/completions", data=payload,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            content = json.loads(response.read())["choices"][0]["message"]["content"]
        result = json.loads(content)
        if not all(isinstance(result.get(k), str) and result[k].strip() for k in ("title", "detail", "impact")):
            raise ValueError("Incomplete agent response")
        if result.get("priority") not in {"High", "Medium", "Low"}:
            result["priority"] = "Medium"
        return {key: result[key].strip() for key in ("title", "detail", "impact", "priority")}
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return fallback


class Handler(BaseHTTPRequestHandler):
    def send_json(self, data, status=200):
        encoded = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        parsed = urlparse(self.path)
        route = parsed.path
        if route == "/api/health":
            try:
                with connect() as db:
                    db.execute("SELECT 1")
            except sqlite3.Error:
                self.send_json({"status": "error"}, 503)
                return
            self.send_json({"status": "ok"})
            return
        if route == "/api/patients":
            query = parse_qs(parsed.query).get("q", [""])[0].strip().casefold()[:80]
            if not query:
                matches = DEMO_PATIENTS
            elif len(query) >= 2:
                matches = [
                    patient for patient in DEMO_PATIENTS
                    if query in " ".join(patient.values()).casefold()
                ][:8]
            else:
                matches = []
            self.send_json({"patients": matches, "synthetic": True})
            return
        if route == "/api/state":
            with connect() as db:
                recommendations = [dict(row) for row in db.execute(
                    "SELECT * FROM recommendations ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, id DESC"
                )]
                runs = {row["agent"]: dict(row) for row in db.execute(
                    "SELECT r.* FROM agent_runs r JOIN (SELECT agent, MAX(id) id FROM agent_runs GROUP BY agent) latest ON r.id=latest.id"
                )}
            self.send_json({
                "metrics": {"occupied": 184, "beds": 212, "ed_holds": 12, "discharge_ready": 7, "staffing": 94, "avg_wait": 38},
                "units": [
                    {"name":"Emergency","occupied":38,"capacity":42,"status":"high"},
                    {"name":"North 4 · Medical","occupied":31,"capacity":36,"status":"watch"},
                    {"name":"South 3 · Surgical","occupied":27,"capacity":34,"status":"normal"},
                    {"name":"Critical Care","occupied":22,"capacity":24,"status":"high"},
                    {"name":"Women & Infants","occupied":19,"capacity":26,"status":"normal"},
                ],
                "patients": DEMO_PATIENTS,
                "recommendations": recommendations,
                "agents": [{"id": a[0], "name": a[1], "description": a[2], "color": a[3],
                            "status": runs.get(a[0], {}).get("status", "ready"),
                            "summary": runs.get(a[0], {}).get("summary", "Monitoring aggregate operational signals")}
                           for a in AGENTS],
                "llm_enabled": bool(os.environ.get("LLM_API_KEY")),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            })
            return
        if route.startswith("/api/"):
            self.send_json({"error": "Not found"}, 404)
            return
        path = ROOT / "static" / ("index.html" if route == "/" else route.lstrip("/"))
        try:
            if not path.resolve().is_relative_to((ROOT / "static").resolve()) or not path.is_file():
                raise FileNotFoundError
            content = path.read_bytes()
        except (OSError, ValueError):
            self.send_error(404)
            return
        content_type = {".html": "text/html", ".css": "text/css", ".js": "application/javascript"}.get(path.suffix, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        route = urlparse(self.path).path
        if route == "/api/agents/run":
            with connect() as db:
                context = {"occupancy": round(184 / 212 * 100), "ed_holds": 12, "discharge_ready": 7,
                           "units": ["Emergency", "North 4 Medical", "South 3 Surgical", "Critical Care", "Women & Infants"]}
            def work(agent):
                result = make_recommendation(agent[0], context)
                return agent, result
            try:
                with ThreadPoolExecutor(max_workers=4) as executor:
                    outputs = list(executor.map(work, AGENTS))
                now = datetime.now(timezone.utc).isoformat()
                with connect() as db:
                    for agent, result in outputs:
                        db.execute("INSERT INTO recommendations(agent,title,detail,impact,priority,created_at) VALUES(?,?,?,?,?,?)",
                                   (agent[0], result["title"], result["detail"], result["impact"], result["priority"], now))
                        db.execute("INSERT INTO agent_runs(agent,status,summary,created_at) VALUES(?,?,?,?)",
                                   (agent[0], "ready", "Analysis complete · recommendation awaiting review", now))
                self.send_json({"ok": True, "count": len(outputs), "llm_enabled": bool(os.environ.get("LLM_API_KEY"))}, 201)
            except sqlite3.Error as exc:
                self.send_json({"error": f"Agent run failed: {exc}"}, 500)
            return
        if route.startswith("/api/recommendations/") and route.endswith("/approve"):
            try:
                recommendation_id = int(route.split("/")[-2])
            except ValueError:
                self.send_json({"error": "Invalid recommendation id"}, 400)
                return
            with connect() as db:
                cursor = db.execute("UPDATE recommendations SET status='approved' WHERE id=? AND status='pending'", (recommendation_id,))
                if cursor.rowcount == 0:
                    self.send_json({"error": "Recommendation not found or already reviewed"}, 404)
                    return
            self.send_json({"ok": True, "id": recommendation_id})
            return
        self.send_json({"error": "Not found"}, 404)

    def log_message(self, fmt, *args):
        if os.environ.get("ACCESS_LOG"):
            super().log_message(fmt, *args)


if __name__ == "__main__":
    initialize()
    port = int(os.environ.get("PORT", "8000"))
    print(f"Command center available at http://127.0.0.1:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
