"""
Lightweight HTTP Server for the Real Estate Financial Feasibility Tool.

Serves the static frontend and exposes JSON endpoints for market intelligence
(IGR + RERA), deterministic Section 1 evaluation, and Groq AI copilot features.
"""

from __future__ import annotations

import json
import mimetypes
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from engine.ai_copilot import (
    GROQ_API_KEY,
    answer_deal_question,
    explain_optimizer_result,
    generate_ic_memo,
    generate_section2_analysis,
    generate_section3_analysis,
    generate_section4_analysis,
    generate_section5_analysis,
    generate_site_precheck,
    parse_site_brief,
    predict_sales_cash_inflow,
    run_what_if_analyst,
)
from engine.cashflow_engine import evaluate_section5, get_section5_defaults, predict_cost_cash_outflow
from engine.cost_engine import evaluate_section4, get_section4_defaults
from engine.fsi_engine import evaluate_section2, get_section2_defaults
from engine.product_mix_engine import evaluate_section3, get_section3_defaults
from engine.sensitivity_engine import evaluate_section6, optimize_mix_and_pricing, run_quick_analysis
from engine.market_data import (
    evaluate_section1,
    filter_igr_transactions,
    filter_rera_projects,
    get_market_context,
    list_all_locations,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"


class FeasibilityHandler(BaseHTTPRequestHandler):
    server_version = "FeasibilityMVP/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        # Clean concise request logs
        print(f"[HTTP] {self.address_string()} - {format % args}")

    def _send_json(self, status: int, payload: Any) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def _serve_static(self, rel_path: str) -> None:
        clean_rel = rel_path.lstrip("/") or "index.html"
        target = (STATIC_DIR / clean_rel).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Static file not found"})
            return

        mime_type, _ = mimetypes.guess_type(str(target))
        content = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime_type or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        try:
            if path == "/api/health":
                self._send_json(
                    HTTPStatus.OK,
                    {"status": "ok", "groq_configured": bool(GROQ_API_KEY)},
                )
            elif path == "/api/locations":
                self._send_json(HTTPStatus.OK, {"locations": list_all_locations()})
            elif path.startswith("/api/market-context/"):
                loc_id = path.removeprefix("/api/market-context/").strip("/")
                self._send_json(HTTPStatus.OK, get_market_context(loc_id))
            elif path == "/api/data/igr":
                loc_id = qs.get("location_id", [None])[0]
                txn_type = qs.get("transaction_type", [None])[0]
                asset_class = qs.get("asset_class", [None])[0]
                rows = filter_igr_transactions(loc_id, txn_type, asset_class)
                self._send_json(HTTPStatus.OK, {"count": len(rows), "transactions": rows})
            elif path == "/api/data/rera":
                loc_id = qs.get("location_id", [None])[0]
                dev_type = qs.get("development_type", [None])[0]
                rows = filter_rera_projects(loc_id, dev_type)
                self._send_json(HTTPStatus.OK, {"count": len(rows), "projects": rows})
            elif path.startswith("/api/"):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown API endpoint: {path}"})
            else:
                self._serve_static(path)
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            body = self._read_json_body()
            if path == "/api/section1/evaluate":
                result = evaluate_section1(body)
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/section2/defaults":
                result = get_section2_defaults(body)
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/section2/evaluate":
                result = evaluate_section2(body)
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/section3/defaults":
                result = get_section3_defaults(body.get("section1") or {}, body.get("section2") or {})
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/section3/evaluate":
                result = evaluate_section3(body)
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/section4/defaults":
                result = get_section4_defaults(
                    body.get("section1") or {},
                    body.get("section2") or {},
                    body.get("section3") or {},
                )
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/section4/evaluate":
                result = evaluate_section4(body)
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/section5/defaults":
                result = get_section5_defaults(
                    body.get("section1") or {},
                    body.get("section2") or {},
                    body.get("section3") or {},
                    body.get("section4") or {},
                )
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/section5/evaluate":
                result = evaluate_section5(body)
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/section6/evaluate":
                result = evaluate_section6(body)
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/optimize-mix":
                result = optimize_mix_and_pricing(body)
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/ai/optimize-rationale":
                opt_res = optimize_mix_and_pricing(body)
                rationale = explain_optimizer_result(opt_res)
                self._send_json(HTTPStatus.OK, {"optimization": opt_res, "rationale": rationale})
            elif path == "/api/ai/predict-inflow":
                model_in = body.get("model") if isinstance(body.get("model"), dict) else body
                result = predict_sales_cash_inflow(model_in, horizon_years=body.get("horizon_years"))
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/predict-outflow":
                model_in = body.get("model") if isinstance(body.get("model"), dict) else body
                result = predict_cost_cash_outflow(model_in, horizon_years=body.get("horizon_years"))
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/quick-analyze":
                brief = str(body.get("brief", ""))
                result = run_quick_analysis(brief)
                self._send_json(HTTPStatus.OK, result)
            elif path == "/api/ai/parse-brief":
                brief = str(body.get("brief", ""))
                parsed = parse_site_brief(brief)
                self._send_json(HTTPStatus.OK, parsed)
            elif path == "/api/ai/site-precheck":
                eval_res = evaluate_section1(body)
                precheck = generate_site_precheck(eval_res)
                self._send_json(HTTPStatus.OK, {"evaluation": eval_res, "precheck": precheck})
            elif path == "/api/ai/section2-check":
                eval_res = evaluate_section2(body)
                analysis = generate_section2_analysis(eval_res)
                self._send_json(HTTPStatus.OK, {"evaluation": eval_res, "analysis": analysis})
            elif path == "/api/ai/section3-check":
                eval_res = evaluate_section3(body)
                analysis = generate_section3_analysis(eval_res)
                self._send_json(HTTPStatus.OK, {"evaluation": eval_res, "analysis": analysis})
            elif path == "/api/ai/section4-check":
                eval_res = evaluate_section4(body)
                analysis = generate_section4_analysis(eval_res)
                self._send_json(HTTPStatus.OK, {"evaluation": eval_res, "analysis": analysis})
            elif path == "/api/ai/section5-check":
                eval_res = evaluate_section5(body)
                analysis = generate_section5_analysis(eval_res)
                self._send_json(HTTPStatus.OK, {"evaluation": eval_res, "analysis": analysis})
            elif path == "/api/ai/section6-memo":
                eval_res = evaluate_section6(body)
                memo = generate_ic_memo(eval_res)
                self._send_json(HTTPStatus.OK, {"evaluation": eval_res, "memo": memo})
            elif path == "/api/ai/deal-qa":
                question = str(body.get("question", ""))
                ans = run_what_if_analyst(body.get("model") or {}, question)
                self._send_json(HTTPStatus.OK, ans)
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown API endpoint: {path}"})
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except json.JSONDecodeError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON request body."})
        except Exception as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})


def run() -> None:
    port = int(os.getenv("PORT", "8000"))
    default_host = "0.0.0.0" if os.getenv("PORT") else "127.0.0.1"
    host = os.getenv("HOST", default_host)
    server = ThreadingHTTPServer((host, port), FeasibilityHandler)
    print(f"Real Estate Feasibility Tool running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
        server.server_close()


if __name__ == "__main__":
    run()
