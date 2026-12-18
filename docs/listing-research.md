# Listing research: DefiLlama Protocol TVL Mover Alerts with n8n, Slack, Google Sheets and a GitHub Action (github)

Date: 2026-12-18
Store: github

## Search terms

- `defillama n8n`: rank before: not found of 5 (GitHub repository search 2026-12-18; top results are furkanorbeyi Actor repos with a 2-node n8n workflow, lrnzsp community node and an unrelated agent)
- `defillama scraper`: rank before: not found of 13 (GitHub repository search 2026-12-18)
- `defi tvl n8n`: rank before: not found of 1 (GitHub repository search 2026-12-18; only furkanorbeyi/mcp-n8n-defillama-protocols-tvl-radar)
- `n8n defi`: rank before: not found of 70 (GitHub repository search 2026-12-18)
- `defillama protocols` in Apify Store: our Actor `benthepythondev/defillama-protocols-scraper` rank before: #5 of 50 (Apify Store API search 2026-12-18)
- `defillama` in Apify Store: rank before: #32 of 50; `defillama scraper`: #46 of 50; `defi tvl`: #14 of 50; `tvl`: #36 of 50
- `defillama` in n8n templates: rank before: not found of 0 (n8n template search returned `totalWorkflows: 0`; `defi tvl` returned 1 unrelated template, 20583, a liquidation risk monitor with 13 views)
- Target repository `benthepythondev00/defillama-protocols-scraper-n8n-workflow` was free on 2026-12-18 (`gh api repos/benthepythondev00/defillama-protocols-scraper-n8n-workflow` answered 404)

## Rivals

- [furkan_orbeyi/defillama-protocols-tvl-radar](https://apify.com/furkan_orbeyi/defillama-protocols-tvl-radar): DefiLlama protocols JSON in about one second from `https://api.llama.fi/protocols`; `$0.002` per result plus `$0.001` per start (Store from `$2.00` per 1,000 results), 1 total user, 0 monthly, no ratings; leads with MCP, n8n, Make and REST compatibility and ships a 2-node `n8n-workflow.json` with an `$env.APIFY_TOKEN` query string and fixed `maxItems: 25`.
- [piotrv1001/defillama-scraper](https://apify.com/piotrv1001/defillama-scraper): chains, protocols, DEXes, fees and stablecoins rows; `$0.00025` per row plus `$0.00005` start (from `$0.25` per 1,000 results), 42 total users, 0 monthly, no ratings; leads with one `type`-tagged dataset and fair billing capped at max charge.
- [logiover/defillama-scraper](https://apify.com/logiover/defillama-scraper): DeFiLlama protocols, protocol detail, chains, yields and stablecoins; from `$1.50` per 1,000 results on Free (`$0.003` per row), 4 total users, 0 monthly, no ratings; leads with five scrape modes, up to 10,000 rows a minute and a changelog.
- [v0iddo/defillama-protocols-snapshot](https://apify.com/v0iddo/defillama-protocols-snapshot): one row per protocol and chain with chain, category and TVL range filters; `$0.0001` per row (from `$0.07` per 1,000 rows with plan discounts), 3 total users, 0 monthly, no ratings; leads with per-chain TVL, listing date, audit count, Twitter and CoinGecko/CMC ids.
- [bicced/n8n-crypto-workflows](https://github.com/bicced/n8n-crypto-workflows): free MIT collection of n8n crypto and DeFi workflow templates; 38 stars, last pushed 2025-11-10; leads with breadth across Solana, Ethereum, BSC, Base, bots and alerts.
- [lrnzsp/n8n-nodes-globalvisions-agent-data](https://github.com/lrnzsp/n8n-nodes-globalvisions-agent-data): free MIT n8n community node covering DeFiLlama yields among other APIs; 0 stars; leads with one node package across several data APIs.

## Applied

- Title: `DefiLlama Protocol TVL Mover Alerts: n8n Workflow and GitHub Action`
- Repository: `benthepythondev00/defillama-protocols-scraper-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/defillama-protocols-scraper-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the DefiLlama Protocols Scraper Apify Actor, keep DeFi protocols whose 1-day or 7-day TVL change crosses a threshold, dedupe each protocol and direction for 30 days, and send a ranked digest to Slack with optional Google Sheets rows.
- Description: Leads with the concrete output (17 flat fields per mover: alert_key, protocol_id, name, symbol, url, category, primary_chain, chains, tvl, change_1d, change_7d, max_move_pct, direction, market_cap, description, source, scraped_at), both delivery paths (n8n and GitHub Action), the TVL floor and threshold filter, 30-day protocol and direction dedupe, Slack digest, Google Sheets rows, JSON and CSV output and dated Apify cost facts. The FAQ answers cost, dedupe, DefiLlama login, category and chain targeting, row counts, null values and error behavior.
- Why: The only n8n workflow for a DefiLlama protocols Actor is furkanorbeyi's 2-node JSON, which uses a query-string token and a fixed `maxItems: 25`, with no threshold, no dedupe, no Slack and no Sheets. The top DefiLlama Actors return rows only and ship no n8n workflow or GitHub Action. Our workflow calls `benthepythondev/defillama-protocols-scraper` with header auth at `$0.00005` start plus `$0.002` per saved protocol row and adds deterministic mover alerts. The target repository name was free.

## Feature baseline

- Scheduled execution: baseline (6 of 6 rivals: every Apify Actor supports Apify schedules and furkanorbeyi ships an n8n Schedule Trigger); ours: yes, tested by `test_workflow_shape` and the Action cron example in README
- Protocol filter input: baseline (5 of 6 rivals: the five DefiLlama Actors filter protocols by chain, category or slug); ours: yes for `query` substring on name, symbol, chain and category plus `maxResults`, tested by `test_runner_build_input` and `test_cli_dry_run`
- Result cap per request: baseline (5 of 6 rivals: the five Actors expose a result cap); ours: yes for `maxResults` 1 to 1000, tested by `test_runner_build_input`
- Structured protocol rows (name, symbol, URL, chain, category, TVL, changes): baseline (5 of 6 rivals); ours: yes, tested by `test_committed_real_run_and_snapshot`, `test_runner_parse_filter_and_rank` and `test_runner_format_digest`
- No DefiLlama login or cookie: baseline (6 of 6 rivals: all call public DefiLlama endpoints); ours: yes, one Apify token only, checked by `test_docs_and_metadata`
- No LLM provider key: baseline (6 of 6 rivals); ours: yes, no LLM key or provider appears in the bundle, checked by `test_docs_and_metadata`
- Cross-run protocol and direction dedupe: differentiator (0 of 6 rivals in an importable workflow); ours: yes, `<protocol_id>:<direction>` for 30 days, tested by `test_code_node_harness` and `test_runner_apply_seen`
- TVL floor and 1d/7d move threshold: differentiator (0 of 6 rivals in an n8n workflow; v0iddo filters by TVL range in the Actor); ours: yes, tested by `test_code_node_harness`, `test_runner_mover_direction_edge_cases` and `test_runner_parse_filter_and_rank`
- Importable n8n workflow JSON written for this Actor: differentiator (0 of 6 rivals for `benthepythondev/defillama-protocols-scraper`; furkanorbeyi targets its own Actor); ours: yes, tested by `test_workflow_shape` and `test_code_node_harness`
- GitHub Action with state file and release in the same package: differentiator (0 of 6 rivals); ours: yes, tested by `test_cli_against_mock_apify_endpoint` and published as tag `v1.0.0`
- Slack digest: differentiator (0 of 6 rivals); ours: yes, configured in the workflow JSON and digest format tested by `test_code_node_harness` and `test_runner_format_digest`
- Google Sheets append: differentiator (0 of 6 rivals); ours: yes, configured in the workflow JSON and covered by `test_docs_and_metadata`
- JSON and CSV output from the CLI: differentiator (0 of 6 rivals); ours: yes, tested by `test_cli_against_mock_apify_endpoint`
- Historical TVL time series per protocol: differentiator (recordsdata and logiover offer history; piotrv1001 covers multi-window chain changes); ours: missing, the Actor returns the current protocol snapshot only (README states this plainly)
- Per-chain TVL breakdown and audit or social ids: differentiator (v0iddo returns per-chain rows, listing date, audits and social ids); ours: missing, the Actor returns one row per protocol with its chain list
- DEX volumes, fees and stablecoin datasets: differentiator (piotrv1001, logiover, recordsdata and real1ty return them); ours: missing, this package stays on protocol TVL rows

## AI search (GEO/AEO)

- "Is there an n8n workflow for DefiLlama protocol TVL alerts?": answered by the README intro, the workflow sticky note and `workflows/defillama-protocol-tvl-watch.json`.
- "How do I get alerts when a DeFi protocol TVL drops 10 percent?": answered by README "Watch settings" and "Duplicate prevention".
- "Can I run the DefiLlama Protocols Scraper from GitHub Actions?": answered by README "GitHub Action" and `action.yml`.
- "How much does a DefiLlama protocol TVL run cost on Apify?": answered by README "Cost and data source" with dated event prices and the Actor page link.
- "Does the DefiLlama protocols scraper need a DefiLlama API key?": answered by README FAQ "Does it need a DefiLlama API key or login?".
- "How is this different from furkanorbeyi's DefiLlama n8n workflow?": answered by README "Compared with other n8n and workflow options" and the FAQ.

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
