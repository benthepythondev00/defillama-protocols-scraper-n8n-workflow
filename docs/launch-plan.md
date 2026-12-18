# Launch week: DefiLlama Protocol TVL Mover Alerts with n8n, Slack and Google Sheets (github)

Date: 2026-12-18

## Day 1

- Engine job publishes `benthepythondev00/defillama-protocols-scraper-n8n-workflow`, pushes the verified bundle, creates the `v1.0.0` release for the GitHub Action, reads back the raw README, workflow JSON, `action.yml`, runner, snapshot and examples, and records the asset through `ecosystem_dist.record_asset` and `organic.record_route`.
- Engine job adds repository topics for `n8n`, `n8n-workflow`, `defillama`, `defi`, `tvl`, `apify`, `github-actions`, `workflow-automation` and `slack`.

## Day 2-3

- Engine job reads GitHub repository traffic (views, clones), stars, forks and release downloads for `defillama-protocols-scraper-n8n-workflow`.
- Draft for Ben only: one short factual reply in an n8n community or crypto data thread where someone asks for DeFi TVL monitoring or an Apify to n8n workflow, disclosing authorship and linking the repository. No unsolicited posts and no n8n template submission, since n8n template submissions are skipped per Ben 2026-10-06.
- Engine job watches Apify Actor runs for `defillama-protocols-scraper` and refreshes the real-run example and README run date after later successful runs.

## Day 4-7

- Engine job compares the Apify Actor run count for `defillama-protocols-scraper` with the day 1 baseline (136 total runs, 2 total users, 1 monthly user and 0 reviews after the live probe on 2026-12-18) to check for referral runs.
- Engine job verifies the live Actor snapshot and pricing still match `data/actor.json` and refreshes it if Apify metadata drifts.
- Engine job answers any GitHub issue with setup problems and fixes the workflow JSON, runner or CSV output if a real import error is reported.

## Measure

- GitHub repository views: at least 50 by day 7
- GitHub clones and release downloads: at least 10 by day 7
- New Apify runs for `defillama-protocols-scraper`: at least 1 attributable to the repository by day 7
- Workflow import or CLI failures reported: 0 unresolved by day 7
