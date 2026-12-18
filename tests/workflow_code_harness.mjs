import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'defillama-protocol-tvl-watch.json'), 'utf8')
);
const node = workflow.nodes.find((item) => item.name === 'Keep movers and build digest');
assert.ok(node, 'workflow must contain the Code node');
const code = node.parameters.jsCode;

const settings = {
  query: 'aave',
  maxResults: 25,
  minTvl: 1000000,
  changeThreshold: 5,
  dedupeDays: 30,
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};

function runCode(input, staticData, config = settings) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    assert.equal(name, 'Set watch settings');
    return { first: () => ({ json: config }) };
  };
  const fn = new Function('$input', '$getWorkflowStaticData', '$', code);
  return fn($input, $getWorkflowStaticData, $);
}

const aaveV3 = {
  protocol_id: '1599',
  name: 'Aave V3',
  symbol: 'AAVE',
  url: 'https://aave.com',
  description: 'Earn interest, borrow assets, and build applications',
  primary_chain: 'Multi-Chain',
  chains: ['Ethereum', 'Base', 'Arbitrum', 'Optimism', 'Polygon'],
  category: 'Lending',
  tvl: 12206245885.854578,
  change_1d: 4.806086078642167,
  change_7d: -2.697912692026449,
  market_cap: null,
  source: 'DefiLlama',
  scraped_at: '2026-12-18T04:03:56.081233+00:00',
};
const aaveHorizon = {
  ...aaveV3,
  protocol_id: '7106',
  name: 'Aave Horizon RWA',
  primary_chain: 'Ethereum',
  chains: ['Ethereum'],
  tvl: 224054475.26,
  change_1d: -0.404081702291478,
  change_7d: -10.143174258071525,
};
const aaveV4 = {
  ...aaveV3,
  protocol_id: '7594',
  name: 'Aave V4',
  primary_chain: 'Multi-Chain',
  chains: ['Ethereum', 'Arc', 'Avalanche', 'Plasma'],
  tvl: 944334635.8908336,
  change_1d: 1.5233119980466938,
  change_7d: 5.481591484732775,
};
const smallProtocol = {
  ...aaveV3,
  protocol_id: '1838',
  name: 'Aave V1',
  primary_chain: 'Ethereum',
  chains: ['Ethereum'],
  tvl: 5314368.03,
  change_1d: 2.88,
  change_7d: 0.48,
};

// Threshold 5 keeps only moves at or above 5 percent in either direction, sorted by move size.
const state = {};
let out = runCode([aaveV3, aaveV4, aaveHorizon, smallProtocol], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 2);
assert.equal(out[0].json.subject, 'DefiLlama TVL movers: 2 new protocol moves');
assert.equal(out[0].json.slackWebhookUrl, settings.slackWebhookUrl);
assert.equal(out[0].json.movers[0].name, 'Aave Horizon RWA');
assert.equal(out[0].json.movers[0].direction, 'down');
assert.equal(out[0].json.movers[0].alert_key, '7106:down');
assert.equal(out[0].json.movers[0].max_move_pct, 10.1432);
assert.equal(out[0].json.movers[1].name, 'Aave V4');
assert.equal(out[0].json.movers[1].direction, 'up');
assert.equal(out[0].json.movers[1].alert_key, '7594:up');
assert.ok(out[0].json.digest.includes('\n\n1. Aave Horizon RWA (AAVE)\nLending | TVL $224.05M | 1d -0.40% | 7d -10.14%'));
assert.ok(out[0].json.digest.includes('Ethereum, Arc, Avalanche +1 more'));
assert.ok(out[0].json.digest.includes('Powered by https://apify.com/benthepythondev/defillama-protocols-scraper'));
assert.ok(state.defiLlamaMoversSeen['7594:up']);
assert.ok(state.defiLlamaMoversSeen['7106:down']);
assert.ok(!state.defiLlamaMoversSeen['1599:up']);

// Second run with the same rows returns no items, so downstream nodes are skipped.
assert.deepEqual(runCode([aaveV3, aaveV4, aaveHorizon, smallProtocol], state), []);

// A protocol that flips direction alerts again because the direction is part of the key.
const flipped = { ...aaveHorizon, change_7d: 12.5, change_1d: 1.0 };
out = runCode([aaveV3, flipped], state);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.movers[0].direction, 'up');
assert.equal(out[0].json.movers[0].alert_key, '7106:up');
assert.equal(out[0].json.subject, 'DefiLlama TVL movers: 1 new protocol move');

// threshold 0 keeps every row above minTvl, including small moves.
out = runCode([aaveV3, smallProtocol], {}, { ...settings, changeThreshold: 0 });
assert.equal(out[0].json.count, 2);
assert.equal(out[0].json.movers[0].name, 'Aave V3');
assert.equal(out[0].json.movers[1].name, 'Aave V1');

// minTvl filters dust protocols.
out = runCode([aaveV3, aaveV4, smallProtocol], {}, { ...settings, minTvl: 10000000, changeThreshold: 0 });
assert.equal(out[0].json.count, 2);
assert.deepEqual(out[0].json.movers.map((row) => row.name), ['Aave V4', 'Aave V3']);

// The Actor's empty-result marker and malformed rows are ignored.
assert.deepEqual(runCode([{ status: 'no_results' }], {}), []);
assert.deepEqual(runCode([], {}), []);
assert.deepEqual(runCode([{}, { name: '', protocol_id: '' }], {}), []);

// A single JSON array item from the HTTP Request node is unwrapped and duplicate protocol ids are removed.
out = runCode([[aaveV4, { ...aaveV4, tvl: 1 }]], {});
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.movers[0].tvl, 944334635.8908336);

// Flat row with nulls is kept when threshold is 0 and reports flat.
out = runCode([{ ...aaveV4, change_1d: null, change_7d: null, tvl: 2000000 }], {}, { ...settings, changeThreshold: 0 });
assert.equal(out[0].json.movers[0].direction, 'flat');
assert.equal(out[0].json.movers[0].max_move_pct, 0);

// Seen keys older than 30 days are pruned and may alert again.
const oldState = { defiLlamaMoversSeen: { '7594:up': Date.now() - 40 * 24 * 60 * 60 * 1000, stale: Date.now() - 40 * 24 * 60 * 60 * 1000 } };
out = runCode([aaveV4], oldState);
assert.equal(out[0].json.count, 1);
assert.ok(!('stale' in oldState.defiLlamaMoversSeen));
assert.ok(oldState.defiLlamaMoversSeen['7594:up'] > Date.now() - 60 * 1000);

// Custom dedupeDays: a key seen 10 days ago alerts again when dedupeDays is 7.
const weekState = { defiLlamaMoversSeen: { '7594:up': Date.now() - 10 * 24 * 60 * 60 * 1000 } };
out = runCode([aaveV4], weekState, { ...settings, dedupeDays: 7 });
assert.equal(out[0].json.count, 1);

// A key seen 10 days ago stays suppressed with the default 30-day window.
const keptState = { defiLlamaMoversSeen: { '7594:up': Date.now() - 10 * 24 * 60 * 60 * 1000 } };
assert.deepEqual(runCode([aaveV4], keptState), []);

console.log('workflow code harness: all checks passed');
