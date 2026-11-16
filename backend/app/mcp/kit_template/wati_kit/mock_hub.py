"""Stand-in for the Hub's read-only data API so a kit can be developed and
validated with no Hub running. Serves the bundled fixtures/ (one real
simulation Lot, ABC123) at the same paths the real Hub exposes
(backend/app/api/routes_data.py, routes_ontology.py), including the short
`wafer_id` form the real route accepts."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import pandas as pd

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


class _Store:
    def __init__(self) -> None:
        self._die: dict[str, pd.DataFrame] = {}
        self._json: dict[str, object] = {}

    def die(self, lot_id: str) -> pd.DataFrame:
        if lot_id not in self._die:
            path = FIXTURES / f"{lot_id}.die.parquet"
            if not path.exists():
                raise KeyError(f"No fixture for lot {lot_id} (fixtures/ has: "
                               f"{sorted(p.name.split('.')[0] for p in FIXTURES.glob('*.die.parquet'))})")
            self._die[lot_id] = pd.read_parquet(path)
        return self._die[lot_id]

    def json(self, name: str):
        if name not in self._json:
            path = FIXTURES / name
            if not path.exists():
                raise KeyError(f"No fixture {name}")
            self._json[name] = json.loads(path.read_text(encoding="utf-8"))
        return self._json[name]


def _records(df: pd.DataFrame) -> list[dict]:
    return json.loads(df.to_json(orient="records"))  # NaN -> null, like the Hub


class Handler(BaseHTTPRequestHandler):
    store = _Store()

    def log_message(self, *_args) -> None:  # keep validate output clean
        pass

    def _send(self, code: int, payload) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        url = urlparse(self.path)
        parts = [unquote(p) for p in url.path.strip("/").split("/") if p]
        query = parse_qs(url.query)
        try:
            if parts == ["health"]:
                return self._send(200, {"status": "ok", "mock_hub": True, "fixtures": str(FIXTURES)})
            if len(parts) == 4 and parts[:2] == ["data", "lots"]:
                lot_id, what = parts[2], parts[3]
                if what == "die":
                    df = self.store.die(lot_id)
                    wafer_id = query.get("wafer_id", [None])[0]
                    if wafer_id:
                        df = df[df["wafer_id"].isin([wafer_id, f"{lot_id}_{wafer_id}"])]
                    return self._send(200, _records(df))
                if what in ("wafers", "bins"):
                    return self._send(200, self.store.json(f"{lot_id}.{what}.json"))
            if parts[:2] == ["ontology", "test-items"]:
                onto = self.store.json("ontology.json")
                if len(parts) == 2:
                    return self._send(200, list(onto.values()))
                if parts[2] in onto:
                    return self._send(200, onto[parts[2]])
                return self._send(404, {"detail": f"Unknown test item: {parts[2]}"})
            return self._send(404, {"detail": f"mock hub does not serve {url.path}"})
        except KeyError as exc:
            return self._send(404, {"detail": str(exc)})


def start(port: int = 0) -> tuple[ThreadingHTTPServer, str]:
    """Start in a daemon thread; port 0 picks a free one. Returns (server, base_url)."""
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def main(port: int = 8777) -> None:
    server, url = start(port)
    print(f"mock hub serving {FIXTURES} at {url}  —  WATI_HUB_URL={url} python server.py   (Ctrl+C to stop)")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()
