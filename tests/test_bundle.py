#!/usr/bin/env python3
"""Offline tests for the n8n workflow, GitHub Action runner and published bundle."""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "defillama-protocol-tvl-watch.json"
ACTOR_URL = "https://apify.com/benthepythondev/defillama-protocols-scraper"
RUNNER_PATH = ROOT / "scripts" / "run_defillama_protocols.py"


def load_runner():
    spec = importlib.util.spec_from_file_location("run_defillama_protocols", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}
        cls.runner = load_runner()

    def test_workflow_shape(self):
        self.assertEqual(
            self.workflow["name"],
            "Send daily DefiLlama protocol TVL mover alerts to Slack and Sheets",
        )
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        expected = {
            "Daily schedule",
            "Set watch settings",
            "Run DefiLlama Protocols Scraper",
            "Keep movers and build digest",
            "Send Slack digest",
            "Split protocol rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        self.assertEqual(
            self.workflow["connections"]["Daily schedule"]["main"][0][0]["node"],
            "Set watch settings",
        )
        self.assertEqual(
            self.workflow["connections"]["Set watch settings"]["main"][0][0]["node"],
            "Run DefiLlama Protocols Scraper",
        )
        self.assertEqual(
            self.workflow["connections"]["Run DefiLlama Protocols Scraper"]["main"][0][0]["node"],
            "Keep movers and build digest",
        )
        targets = [
            row["node"]
            for row in self.workflow["connections"]["Keep movers and build digest"]["main"][0]
        ]
        self.assertEqual(targets, ["Send Slack digest", "Split protocol rows"])
        self.assertEqual(
            self.workflow["connections"]["Split protocol rows"]["main"][0][0]["node"],
            "Append to Google Sheets",
        )

    def test_notes_and_no_embedded_credentials(self):
        notes = [node for node in self.workflow["nodes"] if node["type"] == "n8n-nodes-base.stickyNote"]
        self.assertGreaterEqual(len(notes), 4)
        all_text = json.dumps(self.workflow)
        self.assertIn(ACTOR_URL, all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("apify_api_", all_text)
        self.assertIn("Authorization: Bearer YOUR_APIFY_TOKEN", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_actor_inputs(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set watch settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "query": "string",
            "maxResults": "number",
            "minTvl": "number",
            "changeThreshold": "number",
            "dedupeDays": "number",
            "slackWebhookUrl": "string",
        }
        for name, value_type in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)

    def test_http_node_maps_inputs_to_actor(self):
        params = self.nodes["Run DefiLlama Protocols Scraper"]["parameters"]
        self.assertEqual(
            params["url"],
            "https://api.apify.com/v2/acts/benthepythondev~defillama-protocols-scraper/run-sync-get-dataset-items",
        )
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        body = params["body"]
        self.assertTrue(body.startswith("={{ JSON.stringify("))
        self.assertIn("query", body)
        self.assertIn("maxResults", body)

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "workflow_code_harness.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("all checks passed", proc.stdout)

    def test_runner_build_input(self):
        payload = self.runner.build_input(query="  aave  ", max_results=25)
        self.assertEqual(payload, {"query": "aave", "maxResults": 25})
        self.assertEqual(self.runner.build_input(query="", max_results=1)["query"], "")
        for bad in ({"query": "aave", "max_results": 0}, {"query": "aave", "max_results": 1001}, {"query": "aave", "max_results": "x"}, {"query": "a" * 121, "max_results": 5}):
            with self.assertRaises(ValueError):
                self.runner.build_input(**bad)

    def test_runner_parse_filter_and_rank(self):
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        raw = json.loads((ROOT / "examples" / "raw-run.json").read_text(encoding="utf-8"))
        parsed = self.runner.parse_rows(raw)
        self.assertEqual([row["protocol_id"] for row in parsed], ["1599", "7594", "7106", "111", "1838"])
        self.assertEqual(parsed[0]["chains"][0], "Ethereum")
        self.assertEqual(parsed[0]["alert_key"], "")

        movers = self.runner.rank_movers(parsed, min_tvl=1_000_000, change_threshold=5)
        self.assertEqual([row["protocol_id"] for row in movers], ["7106", "7594"])
        self.assertEqual(movers[0]["direction"], "down")
        self.assertEqual(movers[0]["alert_key"], "7106:down")
        self.assertAlmostEqual(movers[0]["max_move_pct"], 10.1432, places=4)
        self.assertEqual(movers[1]["direction"], "up")
        self.assertEqual(
            self.runner.rank_movers(parsed, min_tvl=1_000_000, change_threshold=0),
            sorted(
                self.runner.rank_movers(parsed, min_tvl=1_000_000, change_threshold=0),
                key=lambda item: (-(item["max_move_pct"] or 0), -(item["tvl"] or 0), item["name"]),
            ),
        )
        self.assertEqual(len(self.runner.rank_movers(parsed, min_tvl=0, change_threshold=0)), len(parsed))
        self.assertEqual(self.runner.rank_movers(parsed, min_tvl=20_000_000_000, change_threshold=0), [])
        self.assertEqual(self.runner.rank_movers([{"status": "no_results"}], min_tvl=0, change_threshold=0), [])
        self.assertEqual(rows[0]["alert_key"], "7106:down")

    def test_runner_mover_direction_edge_cases(self):
        row = {"change_1d": 4.99, "change_7d": -6.0}
        self.assertEqual(self.runner.mover_direction(row, 5), ("down", 6.0))
        row = {"change_1d": 5.0, "change_7d": -9.0}
        self.assertEqual(self.runner.mover_direction(row, 5), ("down", 9.0))
        row = {"change_1d": -5.0, "change_7d": None}
        self.assertEqual(self.runner.mover_direction(row, 5), ("down", 5.0))
        row = {"change_1d": None, "change_7d": 3.0}
        self.assertEqual(self.runner.mover_direction(row, 5), None)
        row = {"change_1d": None, "change_7d": None}
        self.assertEqual(self.runner.mover_direction(row, 0), ("flat", 0.0))
        row = {"change_1d": 1.2, "change_7d": None}
        self.assertEqual(self.runner.mover_direction(row, 0), ("up", 1.2))

    def test_runner_apply_seen(self):
        movers = [
            {"alert_key": "1599:up", "protocol_id": "1599", "direction": "up"},
            {"alert_key": "7106:down", "protocol_id": "7106", "direction": "down"},
        ]
        fresh, state = self.runner.apply_seen(movers, {}, dedupe_days=30, only_new=True, now=1000.0)
        self.assertEqual([row["alert_key"] for row in fresh], ["1599:up", "7106:down"])
        self.assertEqual(set(state), {"1599:up", "7106:down"})
        again, state2 = self.runner.apply_seen(movers, state, dedupe_days=30, only_new=True, now=1001.0)
        self.assertEqual(again, [])
        self.assertEqual(state2, state)
        flipped = [{"alert_key": "7106:up", "protocol_id": "7106", "direction": "up"}]
        fresh, state3 = self.runner.apply_seen(flipped, state, dedupe_days=30, only_new=True, now=1002.0)
        self.assertEqual(len(fresh), 1)
        self.assertIn("7106:up", state3)
        expired = {"1599:up": 1000.0, "stale": 1000.0}
        fresh, state4 = self.runner.apply_seen(movers, expired, dedupe_days=1, only_new=True, now=1000.0 + 2 * 24 * 60 * 60)
        self.assertEqual([row["alert_key"] for row in fresh], ["1599:up", "7106:down"])
        self.assertNotIn("stale", state4)
        unchanged, same = self.runner.apply_seen(movers, {}, dedupe_days=30, only_new=False)
        self.assertEqual(unchanged, movers)
        self.assertEqual(same, {})

    def test_runner_format_digest(self):
        rows = self.runner.rank_movers(
            self.runner.parse_rows(json.loads((ROOT / "examples" / "raw-run.json").read_text(encoding="utf-8"))),
            min_tvl=1_000_000,
            change_threshold=5,
        )
        digest = self.runner.format_digest(rows)
        self.assertIn("DefiLlama protocol TVL movers: 2 new moves", digest)
        self.assertIn("1. Aave Horizon RWA (AAVE)\nLending | TVL $224.05M | 1d -0.40% | 7d -10.14%\nEthereum", digest)
        self.assertIn("Aave V4 (AAVE)", digest)
        self.assertIn(ACTOR_URL, digest)
        single = self.runner.format_digest(rows[:1])
        self.assertIn("DefiLlama protocol TVL movers: 1 new move", single)
        self.assertEqual(self.runner.format_digest([]), "DefiLlama protocol TVL movers: 0 new moves")

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--query", " lending ",
                "--max-results", "15",
                "--min-tvl", "5000000",
                "--change-threshold", "7.5",
                "--dedupe-days", "14",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["input"], {"query": "lending", "maxResults": 15})
        self.assertEqual(
            data["filters"],
            {"minTvl": 5000000.0, "changeThreshold": 7.5, "onlyNew": False, "dedupeDays": 14},
        )

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server

    def test_cli_against_mock_apify_endpoint(self):
        captured = {}
        rows = json.loads((ROOT / "examples" / "raw-run.json").read_text(encoding="utf-8"))

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                captured["path"] = self.path
                captured["auth"] = self.headers.get("Authorization")
                captured["probe"] = self.headers.get("X-IE-Probe")
                captured["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
                payload = json.dumps(rows).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "movers.json"
                csv_path = pathlib.Path(tmp) / "movers.csv"
                state_path = pathlib.Path(tmp) / "seen.json"
                gh_path = pathlib.Path(tmp) / "github-output.txt"
                env = {k: v for k, v in os.environ.items() if k != "APIFY_TOKEN"}
                base = [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                    "--query", "aave",
                    "--max-results", "5",
                    "--min-tvl", "1000000",
                    "--change-threshold", "5",
                    "--only-new",
                    "--dedupe-days", "30",
                    "--state-path", str(state_path),
                    "--output", str(out_path),
                    "--csv-output", str(csv_path),
                    "--github-output", str(gh_path),
                    "--probe",
                ]
                proc = subprocess.run(base, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(captured["auth"], "Bearer test-token")
                self.assertEqual(captured["probe"], "1")
                self.assertIn("timeout=300", captured["path"])
                self.assertEqual(captured["body"], {"query": "aave", "maxResults": 5})
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual([row["protocol_id"] for row in written], ["7106", "7594"])
                self.assertEqual(written[0]["alert_key"], "7106:down")
                self.assertEqual(written[0]["chains"], ["Ethereum"])
                with csv_path.open(encoding="utf-8", newline="") as handle:
                    csv_rows = list(csv.DictReader(handle))
                self.assertEqual(len(csv_rows), 2)
                self.assertEqual(csv_rows[0]["name"], "Aave Horizon RWA")
                self.assertEqual(csv_rows[0]["chains"], "Ethereum")
                state = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(set(state), {"7106:down", "7594:up"})
                gh_text = gh_path.read_text(encoding="utf-8")
                self.assertIn("count=2", gh_text)
                self.assertIn("output_path=", gh_text)
                self.assertIn("csv_path=", gh_text)
                self.assertIn("DEFILLAMA_EOF", gh_text)

                second = subprocess.run(base, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env)
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertIn("0 new moves", second.stdout)
                self.assertEqual(json.loads(out_path.read_text(encoding="utf-8")), [])
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_reports_http_failure(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = b'{"error":{"message":"actor failed"}}'
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            proc = subprocess.run(
                [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("HTTP 500", proc.stderr)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_rejects_bad_flags(self):
        for extra in (["--min-tvl", "-1"], ["--change-threshold", "-2"], ["--dedupe-days", "0"]):
            proc = subprocess.run(
                [sys.executable, str(RUNNER_PATH), "--dry-run", *extra],
                cwd=ROOT,
                text=True,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(proc.returncode, 2, extra)
            self.assertIn("Invalid input", proc.stderr)

    def test_committed_real_run_and_snapshot(self):
        raw = json.loads((ROOT / "examples" / "raw-run.json").read_text(encoding="utf-8"))
        self.assertEqual(len(raw), 5)
        required = {"protocol_id", "name", "symbol", "url", "primary_chain", "chains", "category", "tvl", "change_1d", "change_7d", "source", "scraped_at"}
        for row in raw:
            self.assertTrue(required.issubset(row), required - set(row))
            self.assertNotEqual(row.get("status"), "no_results")
        self.assertEqual(raw[0]["protocol_id"], "1599")
        self.assertEqual(raw[0]["name"], "Aave V3")
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["alert_key"], "7106:down")
        self.assertEqual(rows[0]["name"], "Aave Horizon RWA")
        self.assertAlmostEqual(rows[0]["max_move_pct"], 10.1432, places=4)
        snapshot = json.loads((ROOT / "data" / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/defillama-protocols-scraper")
        self.assertEqual(snapshot["actor_id"], "HzwWgPli9W6nCmGLo")
        self.assertEqual(snapshot["store_url"], ACTOR_URL)
        self.assertEqual(snapshot["pricing_model"], "PAY_PER_EVENT")
        prices = {event["event"]: event["price_usd"] for event in snapshot["pricing_events"]}
        self.assertIn("apify-default-dataset-item", prices)
        self.assertGreater(prices["apify-default-dataset-item"], 0)

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("n8n", readme)
        self.assertIn(ACTOR_URL, readme)
        self.assertIn("Import from File", readme)
        self.assertIn("Authorization: Bearer", readme)
        self.assertIn("GitHub Action", readme)
        self.assertIn("FAQ", readme)
        self.assertIn("docs.llama.fi", readme)
        self.assertIn("not affiliated with or endorsed by DefiLlama", readme)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("n8n", llms)
        self.assertIn(ACTOR_URL, llms)
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        self.assertIn("using: composite", action)
        self.assertIn("apify_token", action)
        self.assertIn("github.action_path", action)
        self.assertIn("change_threshold", action)
        self.assertIn("state_path", action)
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for heading in ("# Listing research:", "## Search terms", "## Rivals", "## Applied", "## Feature baseline", "## AI search"):
            self.assertIn(heading, listing)
        launch = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for heading in ("# Launch week:", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(heading, launch)
        producers = ("github.io", "stripe.com", "gumroad.com", "rapidapi.com", "paypal.com", "lemonsqueezy", "apify_api_", "listingrail")
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "tests" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for bad in producers:
                self.assertNotIn(bad, text.lower(), f"{bad} in {path.relative_to(ROOT)}")
            if path.suffix != ".json":
                self.assertNotIn("\u2014", text, f"em dash in {path.relative_to(ROOT)}")
                self.assertNotIn("\u2013", text, f"en dash in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
