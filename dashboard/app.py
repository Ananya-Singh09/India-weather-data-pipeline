"""Live dashboard for the warehouse, served with Python's standard library only.

    python -m dashboard.app            # http://localhost:8000

Routes:
    /              HTML dashboard
    /api/latest    latest complete day, one row per city (JSON)
    /api/history   full daily history (JSON)
    /api/runs      last 10 pipeline runs (JSON)
    /healthz       health check for Render
"""
import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DB_PATH = Path(os.environ.get("WAREHOUSE_DB", Path(__file__).resolve().parent.parent / "data" / "warehouse.db"))
TEMPLATE = (Path(__file__).resolve().parent / "index.html").read_text()

LATEST_SQL = """
SELECT c.name AS city, c.state, d.date, f.temp_max_c, f.temp_min_c, f.precipitation_mm,
       f.wind_max_kmh, f.pm25_avg, f.pm25_max, f.pm10_avg, f.aqi_category
FROM fact_daily_weather f
JOIN dim_city c USING (city_id)
JOIN dim_date d USING (date_id)
WHERE f.date_id = (SELECT MAX(date_id) FROM fact_daily_weather)
ORDER BY f.pm25_avg DESC
"""

HISTORY_SQL = """
SELECT c.name AS city, d.date, f.temp_max_c, f.temp_min_c, f.pm25_avg
FROM fact_daily_weather f
JOIN dim_city c USING (city_id)
JOIN dim_date d USING (date_id)
ORDER BY d.date, c.name
"""

RUNS_SQL = """
SELECT run_id, started_at, finished_at, status, rows_loaded, message
FROM pipeline_runs ORDER BY run_id DESC LIMIT 10
"""


def query(sql: str) -> list[dict]:
    if not DB_PATH.exists():
        return []
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql).fetchall()]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


class Handler(BaseHTTPRequestHandler):
    def _send(self, body: str, content_type: str, status: int = 200) -> None:
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_HEAD(self):  # noqa: N802 (uptime checkers send HEAD requests)
        self.do_GET()

    def do_GET(self):  # noqa: N802 (http.server naming)
        path = self.path.split("?")[0]
        if path == "/":
            self._send(TEMPLATE, "text/html")
        elif path == "/api/latest":
            self._send(json.dumps(query(LATEST_SQL)), "application/json")
        elif path == "/api/history":
            self._send(json.dumps(query(HISTORY_SQL)), "application/json")
        elif path == "/api/runs":
            self._send(json.dumps(query(RUNS_SQL)), "application/json")
        elif path == "/healthz":
            self._send(json.dumps({"ok": True, "warehouse": DB_PATH.exists()}), "application/json")
        else:
            self._send(json.dumps({"error": "not found"}), "application/json", 404)

    def log_message(self, fmt, *args):
        print(f"{self.address_string()} {fmt % args}", flush=True)


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Dashboard on http://0.0.0.0:{port} (warehouse: {DB_PATH})", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
