#!/usr/bin/env python3
"""Run the DefiLlama Protocols Scraper Apify Actor and save protocol TVL movers.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~defillama-protocols-scraper/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/defillama-protocols-scraper"
SOURCE = "DefiLlama"
CSV_FIELDS = (
    "alert_key",
    "protocol_id",
    "name",
    "symbol",
    "url",
    "category",
    "primary_chain",
    "chains",
    "tvl",
    "change_1d",
    "change_7d",
    "max_move_pct",
    "direction",
    "market_cap",
    "description",
    "source",
    "scraped_at",
)


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


def env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be a number, got {raw!r}") from exc


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def clean(value: object) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def number_or_none(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def build_input(*, query: str = "aave", max_results: int = 25) -> dict:
    try:
        limit = int(max_results)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_results must be an integer between 1 and 1000") from exc
    if not 1 <= limit <= 1000:
        raise ValueError("max_results must be between 1 and 1000")
    text = clean(query)
    if len(text) > 120:
        raise ValueError("query must be 120 characters or fewer")
    return {"query": text, "maxResults": limit}


def normalize_row(row: object) -> dict | None:
    if not isinstance(row, dict) or row.get("status") == "no_results":
        return None
    protocol_id = clean(row.get("protocol_id"))
    name = clean(row.get("name"))
    if not protocol_id and not name:
        return None
    chains = row.get("chains")
    if isinstance(chains, list):
        chains = [clean(chain) for chain in chains if clean(chain)]
    else:
        chains = [part for part in (clean(chains),) if part]
    return {
        "alert_key": "",
        "protocol_id": protocol_id or name.lower().replace(" ", "-"),
        "name": name or protocol_id,
        "symbol": clean(row.get("symbol")),
        "url": clean(row.get("url")),
        "category": clean(row.get("category")),
        "primary_chain": clean(row.get("primary_chain")),
        "chains": chains,
        "tvl": number_or_none(row.get("tvl")),
        "change_1d": number_or_none(row.get("change_1d")),
        "change_7d": number_or_none(row.get("change_7d")),
        "market_cap": number_or_none(row.get("market_cap")),
        "description": clean(row.get("description")),
        "source": clean(row.get("source")) or SOURCE,
        "scraped_at": clean(row.get("scraped_at")),
    }


def parse_rows(response: object) -> list[dict]:
    """Accept the dataset JSON array, a single item, or a wrapped data object."""
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("data"), list):
        rows = response["data"]
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        item = normalize_row(row)
        if not item or item["protocol_id"] in seen:
            continue
        seen.add(item["protocol_id"])
        out.append(item)
    return out


def mover_direction(row: dict, change_threshold: float) -> tuple[str, float] | None:
    threshold = max(0.0, float(change_threshold))
    moves = [
        value
        for value in (row.get("change_1d"), row.get("change_7d"))
        if value is not None and abs(value) >= threshold
    ]
    if not moves:
        if threshold > 0:
            return None
        lead = row.get("change_1d") if row.get("change_1d") is not None else row.get("change_7d")
        if lead is None:
            return ("flat", 0.0)
        return ("up" if lead >= 0 else "down", abs(lead))
    lead = max(moves, key=abs)
    return ("up" if lead >= 0 else "down", abs(lead))


def rank_movers(rows: list[dict], *, min_tvl: float = 0.0, change_threshold: float = 5.0) -> list[dict]:
    ranked: list[dict] = []
    for row in rows:
        tvl = row.get("tvl")
        if tvl is None or tvl < float(min_tvl):
            continue
        move = mover_direction(row, change_threshold)
        if not move:
            continue
        direction, max_move = move
        item = dict(row)
        item["direction"] = direction
        item["max_move_pct"] = round(max_move, 4)
        item["alert_key"] = f"{item['protocol_id']}:{direction}"
        ranked.append(item)
    ranked.sort(key=lambda item: (-(item.get("max_move_pct") or 0), -(item.get("tvl") or 0), item.get("name") or ""))
    return ranked


def apply_seen(
    rows: list[dict],
    state: dict,
    *,
    dedupe_days: int = 30,
    only_new: bool = True,
    now: float | None = None,
) -> tuple[list[dict], dict]:
    if not only_new:
        return rows, state
    stamp = time.time() if now is None else now
    cutoff = stamp - dedupe_days * 24 * 60 * 60
    pruned = {
        key: value
        for key, value in (state or {}).items()
        if isinstance(value, (int, float)) and value >= cutoff
    }
    fresh = [row for row in rows if row.get("alert_key") not in pruned]
    for row in fresh:
        pruned[row["alert_key"]] = stamp
    return fresh, pruned


def format_tvl(value: object) -> str:
    number = number_or_none(value)
    if number is None:
        return "n/a"
    if abs(number) >= 1e9:
        return f"${number / 1e9:.2f}B"
    if abs(number) >= 1e6:
        return f"${number / 1e6:.2f}M"
    if abs(number) >= 1e3:
        return f"${number / 1e3:.1f}K"
    return f"${number:,.0f}"


def format_change(value: object) -> str:
    number = number_or_none(value)
    if number is None:
        return "n/a"
    return f"{number:+.2f}%"


def chain_label(row: dict, limit: int = 3) -> str:
    chains = row.get("chains") or []
    if not isinstance(chains, list):
        chains = [str(chains)]
    label = ", ".join(chains[:limit])
    if len(chains) > limit:
        label += f" +{len(chains) - limit} more"
    return label


def format_digest(rows: list[dict]) -> str:
    if not rows:
        return "DefiLlama protocol TVL movers: 0 new moves"
    blocks = []
    for index, row in enumerate(rows, start=1):
        symbol = f" ({row['symbol']})" if row.get("symbol") else ""
        head = f"{index}. {row.get('name') or 'Unknown protocol'}{symbol}"
        meta = [
            row.get("category") or "",
            f"TVL {format_tvl(row.get('tvl'))}",
            f"1d {format_change(row.get('change_1d'))}",
            f"7d {format_change(row.get('change_7d'))}",
        ]
        lines = [head, " | ".join(part for part in meta if part)]
        chains = chain_label(row)
        if chains:
            lines.append(chains)
        if row.get("url"):
            lines.append(row["url"])
        blocks.append("\n".join(lines))
    count = len(rows)
    word = "move" if count == 1 else "moves"
    return (
        f"DefiLlama protocol TVL movers: {count} new {word}\n\n"
        + "\n\n".join(blocks)
        + f"\n\nPowered by {ACTOR_URL}"
    )


def request_rows(endpoint: str, payload: dict, token: str, *, probe: bool = False, timeout: int = 300) -> object:
    url = f"{endpoint}?timeout={timeout}&format=json&clean=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "defillama-protocols-scraper-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Apify Actor request failed with HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify Actor request failed: {exc.reason}") from exc
    try:
        return json.loads(body) if body.strip() else []
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Apify Actor returned non-JSON output: {body[:200]}") from exc


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<DEFILLAMA_EOF\n{value}\nDEFILLAMA_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def _load_state(path: pathlib.Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_atomic(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def write_csv(path: pathlib.Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            out = {key: row.get(key) for key in CSV_FIELDS}
            out["chains"] = "; ".join(row.get("chains") or [])
            writer.writerow(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the DefiLlama Protocols Scraper Actor and save TVL movers.")
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("DEFILLAMA_APIFY_TOKEN"))
    parser.add_argument("--query", default=os.environ.get("DEFILLAMA_QUERY", "aave"))
    parser.add_argument("--max-results", type=int, default=env_int("DEFILLAMA_MAX_RESULTS", 25))
    parser.add_argument("--min-tvl", type=float, default=env_float("DEFILLAMA_MIN_TVL", 1_000_000.0))
    parser.add_argument(
        "--change-threshold",
        type=float,
        default=env_float("DEFILLAMA_CHANGE_THRESHOLD", 5.0),
    )
    parser.add_argument(
        "--only-new",
        action="store_true",
        default=env_bool("DEFILLAMA_ONLY_NEW", False),
        help="Drop protocol alerts already recorded in --state-path within --dedupe-days",
    )
    parser.add_argument("--state-path", default=os.environ.get("DEFILLAMA_STATE_PATH", "defillama-tvl-seen.json"))
    parser.add_argument("--dedupe-days", type=int, default=env_int("DEFILLAMA_DEDUPE_DAYS", 30))
    parser.add_argument("--output", default=os.environ.get("DEFILLAMA_OUTPUT_PATH", "defillama-tvl-movers.json"))
    parser.add_argument("--csv-output", default=os.environ.get("DEFILLAMA_CSV_PATH", "defillama-tvl-movers.csv"))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--endpoint", default=os.environ.get("DEFILLAMA_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--timeout", type=int, default=env_int("DEFILLAMA_TIMEOUT", 300))
    parser.add_argument("--probe", action="store_true", help="Add the X-IE-Probe header for live QA checks")
    parser.add_argument("--dry-run", action="store_true", help="Print the Actor input and exit without a request")
    args = parser.parse_args(argv)

    try:
        payload = build_input(query=args.query, max_results=args.max_results)
        if args.min_tvl < 0:
            raise ValueError("min_tvl must be 0 or greater")
        if args.change_threshold < 0:
            raise ValueError("change_threshold must be 0 or greater")
        if args.dedupe_days < 1:
            raise ValueError("dedupe_days must be at least 1")
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        print(
            json.dumps(
                {
                    "endpoint": args.endpoint,
                    "input": payload,
                    "filters": {
                        "minTvl": args.min_tvl,
                        "changeThreshold": args.change_threshold,
                        "onlyNew": bool(args.only_new),
                        "dedupeDays": args.dedupe_days,
                    },
                },
                indent=2,
            )
        )
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    try:
        response = request_rows(args.endpoint, payload, args.token, probe=args.probe, timeout=args.timeout)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    rows = parse_rows(response)
    movers = rank_movers(rows, min_tvl=args.min_tvl, change_threshold=args.change_threshold)
    state_path = pathlib.Path(args.state_path)
    new_state = None
    if args.only_new:
        state = _load_state(state_path)
        movers, new_state = apply_seen(movers, state, dedupe_days=args.dedupe_days, only_new=True)

    digest = format_digest(movers)
    output_path = pathlib.Path(args.output)
    _write_atomic(output_path, json.dumps(movers, indent=2, ensure_ascii=False) + "\n")

    csv_path = pathlib.Path(args.csv_output)
    write_csv(csv_path, movers)

    if new_state is not None:
        _write_atomic(state_path, json.dumps(new_state, indent=2, sort_keys=True) + "\n")

    print(digest)
    print(f"\nSaved {len(movers)} protocol rows to {output_path} and {csv_path}")
    if args.github_output:
        write_github_output(
            args.github_output,
            {
                "count": str(len(movers)),
                "digest": digest,
                "output_path": str(output_path),
                "csv_path": str(csv_path),
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
