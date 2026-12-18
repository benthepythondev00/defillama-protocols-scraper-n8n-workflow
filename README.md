# DefiLlama Protocol TVL Mover Alerts: n8n Workflow and GitHub Action

This repository contains an importable **n8n workflow** and a matching **GitHub Action** that run the [DefiLlama Protocols Scraper](https://apify.com/benthepythondev/defillama-protocols-scraper) Apify Actor on a schedule, keep DeFi protocols whose 1-day or 7-day TVL change crosses a threshold, suppress repeated protocol and direction alerts for 30 days, and deliver a ranked digest to Slack with optional Google Sheets rows. It is built for DeFi analysts, treasury and risk teams, market-data engineers and crypto researchers watching protocol TVL moves.

The workflow runs with one Apify API token and n8n workflow static data. It needs no database, Airtable base, LLM provider key or DefiLlama API key. This project is not affiliated with or endorsed by DefiLlama.

## What is in this repository

- `workflows/defillama-protocol-tvl-watch.json`: importable n8n workflow with sticky notes, a Set node for every watch setting, an HTTP Request to the Actor run-sync endpoint, a Code node with TVL floor, change-threshold filter, 30-day protocol and direction dedupe and digest builder, a Slack digest node and a Google Sheets append node.
- `action.yml` and `scripts/run_defillama_protocols.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, apply the same filters and dedupe, and write a JSON array, a flat CSV and a plain-text digest.
- `examples/raw-run.json`: five raw rows returned by a live Actor run on 18 December 2026 for `query: "aave"`, `maxResults: 5`.
- `examples/real-run.json`: the same five rows normalized and ranked with the schema this package documents.
- `examples/input-real-run.json`: the input used for that live run.
- `data/actor.json`: snapshot of the public Apify Store metadata and current pay-per-event pricing, checked by `scripts/generate_snapshot.py --check`.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI, a mock Apify endpoint, the real-run fixtures and the published bundle.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create an n8n **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header looks like `Authorization: Bearer YOUR_APIFY_TOKEN`). Never paste a token into the workflow JSON.
2. In n8n, create a new workflow, choose **Import from File** and select `workflows/defillama-protocol-tvl-watch.json`.
3. Open **Set watch settings** and edit the values. The defaults scan `aave`, return up to 25 protocol rows, drop protocols under `$1,000,000` TVL, alert on a 1-day or 7-day TVL move of at least `5` percent in either direction, dedupe for 30 days and carry a Slack webhook placeholder.
4. Select your Header Auth credential on **Run DefiLlama Protocols Scraper**.
5. Replace the Slack webhook URL in **Set watch settings** and the Google Sheet ID on **Append to Google Sheets**. Disable either destination node if you only need one.
6. Click **Execute workflow** once to confirm rows. The first run treats every matching mover as new, so use it to seed the snapshot, then activate **Daily schedule**.

If no protocol matches the filter, or every mover was seen in the last 30 days, the Code node returns no items and the Slack and Sheets nodes are skipped.

## Watch settings

| Setting | Default | What it does |
|---|---|---|
| `query` | `aave` | Optional protocol, symbol, chain or category substring such as `aave`, `lending`, `ethereum` or `arbitrum`. Leave empty to scan all protocols up to `maxResults`. |
| `maxResults` | `25` | Maximum DefiLlama protocol rows the Actor saves per run, 1 to 1000. |
| `minTvl` | `1000000` | Drop protocols whose TVL in USD is below this floor. |
| `changeThreshold` | `5` | Alert when the 1-day or 7-day TVL change is at least this percent in either direction. Set `0` to keep every protocol above `minTvl`, including flat rows. |
| `dedupeDays` | `30` | Days a protocol and direction pair stays suppressed in n8n workflow static data or the CLI state file. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The workflow sends `query` and `maxResults` as the Actor input schema. `minTvl`, `changeThreshold` and `dedupeDays` run in the Code node after the Actor saves rows.

## Output fields

Each new mover becomes one row with these fields:

| Field | Example |
|---|---|
| `alert_key` | `7106:down` |
| `protocol_id` | `7106` |
| `name` | `Aave Horizon RWA` |
| `symbol` | `AAVE` |
| `url` | `https://app.aave.com/markets/?marketName=proto_horizon_v3` |
| `category` | `Lending` |
| `primary_chain` | `Ethereum` |
| `chains` | `["Ethereum"]` |
| `tvl` | `224054475.26115555` |
| `change_1d` | `-0.404081702291478` |
| `change_7d` | `-10.143174258071525` |
| `max_move_pct` | `10.1432` |
| `direction` | `down` or `up` (or `flat` when `changeThreshold` is `0`) |
| `market_cap` | `1419404191.411062` or `null` when DefiLlama has no figure |
| `description` | Protocol description from DefiLlama |
| `source` | `DefiLlama` |
| `scraped_at` | `2026-12-18T04:03:56.081233+00:00` |

The Slack digest lists new movers sorted by `max_move_pct`, then TVL, with TVL formatted as `$224.05M` or `$12.21B` and both change percentages shown. Google Sheets receives one row per mover.

## Duplicate prevention

The workflow stores seen `alert_key` values in n8n workflow static data for 30 days. The key is `<protocol_id>:<direction>`, so a protocol that drops 10 percent alerts once, and only alerts again if it flips direction or the 30-day window expires. The GitHub Action and CLI keep the same keys in `state_path`.

Because the workflow filters and deduplicates after the Actor returns rows, a scheduled run still pays Actor per-row charges for rows you saw on an earlier day. Keep `query` and `maxResults` narrow to control spend.

## GitHub Action

The same repository ships a composite GitHub Action for scheduled or CI runs without n8n:

```yaml
name: DefiLlama protocol TVL movers

on:
  schedule:
    - cron: "0 8 * * *"
  workflow_dispatch:

jobs:
  tvl:
    runs-on: ubuntu-latest
    steps:
      - uses: benthepythondev00/defillama-protocols-scraper-n8n-workflow@v1.0.0
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          query: "lending"
          max_results: "100"
          min_tvl: "10000000"
          change_threshold: "5"
          only_new: "true"
          output_path: "defillama-tvl-movers.json"
          csv_path: "defillama-tvl-movers.csv"
```

The Action writes the JSON array to `output_path`, the flat CSV to `csv_path`, updates the seen state file when `only_new` is true, and exposes four outputs: `count`, `digest`, `output_path` and `csv_path`. Use the digest in a Slack or email step.

Run the same runner locally with Python 3.9 or newer:

```bash
APIFY_TOKEN=your_token python3 scripts/run_defillama_protocols.py \
  --query "lending" \
  --max-results 100 \
  --min-tvl 10000000 \
  --change-threshold 5 \
  --only-new \
  --output defillama-tvl-movers.json \
  --csv-output defillama-tvl-movers.csv
```

Add `--dry-run` to print the Actor input and filter settings without making a request.

## Cost and data source

The workflow and runner code are MIT licensed and free. Apify bills the Actor separately under pay-per-event pricing. Every run charges a start event plus one per-result event for each protocol row the Actor saves to its dataset.

As of 18 December 2026, the Apify Store page listed the Actor from `$1.60` per 1,000 results, and the current event prices were `$0.00005` per run start and `$0.002` per saved protocol row (about `$2.00` per 1,000 rows plus the start event). Check the [Actor page](https://apify.com/benthepythondev/defillama-protocols-scraper) for current rates and plan discounts before your first paid run.

The Actor reads DefiLlama's public unauthenticated endpoint `https://api.llama.fi/protocols`. DefiLlama publishes TVL and protocol metadata openly; its [documentation](https://docs.llama.fi/) and [pro plan page](https://docs.llama.fi/pro-api) describe the free Open tier and the paid Pro tier. This package only reads the public endpoint through the Actor and never needs a DefiLlama account.

## Compared with other n8n and workflow options

| Option | What it offers | How this repository differs |
|---|---|---|
| [furkan_orbeyi/defillama-protocols-tvl-radar](https://apify.com/furkan_orbeyi/defillama-protocols-tvl-radar) | Apify Actor with an `n8n-workflow.json` in its GitHub repo: two nodes, a 6-hour Schedule Trigger and an HTTP Request using `$env.APIFY_TOKEN` in the query string and a fixed `maxItems: 25`. | Runs the `benthepythondev/defillama-protocols-scraper` Actor with header-auth credentials, TVL floor, change-threshold filtering, 30-day protocol and direction dedupe, a Slack digest, Google Sheets append and a GitHub Action with JSON and CSV output. |
| [piotrv1001/defillama-scraper](https://apify.com/piotrv1001/defillama-scraper) | DefiLlama chains, protocols, DEXes, fees and stablecoins rows at `$0.00025` per row, default 100 chains. | Ships the missing automation layer: schedule, mover threshold, dedupe, Slack and Sheets, plus an Action, instead of raw rows only. |
| [logiover/defillama-scraper](https://apify.com/logiover/defillama-scraper) | Multi-mode DefiLlama Actor covering protocols, protocol detail, chains, yields and stablecoins, from `$1.50` per 1,000 results. | Adds n8n and Action delivery with a mover threshold and dedupe; README states this package reads only protocol snapshot rows. |
| [v0iddo/defillama-protocols-snapshot](https://apify.com/v0iddo/defillama-protocols-snapshot) | One row per protocol and chain at `$0.0001` per row with chain, category and TVL range filters. | Works on one row per protocol with TVL changes, dedupe, Slack and Sheets delivery. |
| [bicced/n8n-crypto-workflows](https://github.com/bicced/n8n-crypto-workflows) | Free MIT collection of n8n crypto, DeFi and alert workflows; 38 stars. | Purpose-built for DefiLlama protocol TVL movers with an Apify Actor call, dedupe state and Slack and Sheets outputs. |

## FAQ

### What does the workflow return?

One row per new DeFi protocol mover with `alert_key`, `protocol_id`, `name`, `symbol`, protocol URL, `category`, `primary_chain`, all `chains`, `tvl`, `change_1d`, `change_7d`, `max_move_pct`, `direction`, `market_cap`, `description`, `source` and `scraped_at`.

### Does it send only new movers?

Yes. The Code node stores seen `<protocol_id>:<direction>` keys in n8n workflow static data or the CLI state file for 30 days. Repeated runs skip movers already seen; a protocol that flips direction alerts again. When no new mover remains, the workflow returns no items and sends nothing.

### Does it need a DefiLlama API key or login?

No. The Actor reads DefiLlama's public unauthenticated endpoint. The only external credential is an Apify API token; Slack and Google Sheets are optional destinations.

### How much does a run cost?

Apify pay-per-event pricing applies: a start event plus one per-result event for every protocol row saved to the dataset. On 18 December 2026 the current event prices were `$0.00005` per run start and `$0.002` per protocol row, which is about `$2.00` per 1,000 rows plus the start event. The exact rates and plan discounts are on the [DefiLlama Protocols Scraper Actor page](https://apify.com/benthepythondev/defillama-protocols-scraper).

### How do I scan a category, chain or single protocol?

Set `query` to a substring such as `lending`, `liquid staking`, `ethereum` or `aave`. The Actor matches the substring against protocol name, symbol, chain and category. Leave `query` empty to keep all protocols up to `maxResults`.

### Why do I see fewer protocols than maxResults?

The Actor filters the DefiLlama protocol list by `query` before slicing to `maxResults`, and this workflow then drops rows under `minTvl` and rows whose 1-day and 7-day changes stay inside `changeThreshold`. If nothing matches, the run returns zero movers.

### What happens when DefiLlama changes or is unavailable?

The Actor retries transient errors with backoff. If it still cannot get a usable response it fails, the Apify endpoint returns an error, and the n8n HTTP Request node stops the workflow so no partial or stale alert is sent. Check the Actor run log and retry later.

### Does it handle tokens with null market cap?

Yes. Fields DefiLlama does not publish, such as `market_cap` for some protocols, stay `null` in JSON and empty in CSV. No value is invented.

## Development

```bash
python3 -m unittest discover -s tests -v
node tests/workflow_code_harness.mjs
python3 scripts/generate_snapshot.py --check
```

The test suite validates the workflow structure, input mapping, TVL floor and threshold logic, 30-day deduplication, digest format, mock HTTP requests, committed real run rows and the live Actor snapshot.

## Attribution

Built on the **DefiLlama Protocols Scraper** Actor by benthepythondev on Apify: [https://apify.com/benthepythondev/defillama-protocols-scraper](https://apify.com/benthepythondev/defillama-protocols-scraper). Use the Actor page for the live input schema, output schema and pricing. DefiLlama and its marks belong to their respective owners.
