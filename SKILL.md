---
name: emd-hunter
description: >-
  Hunt exact-match utility domains (EMDs) that are actually worth building, ranked by expected value with a month-by-month revenue/ROI projection. Use when asked which micro-tool/utility domain to build or buy, to find available keyword domains (calculator/converter/generator/formatter/checker), to score domain opportunities by EV/ROI, or to sanity-check a domain idea before spending money. Buy-and-hold is rejected by design: the output is one build decision, not a domain portfolio.
---

# emd-hunter: exact-match utility domains, ranked by EV

**Thesis:** buying and holding EMDs is a losing trade (no ranking boost, renewal fees, thin buyer demand). Using search data to find an available EMD and *shipping a single-purpose tool on it the same week* is the profitable play. This skill produces one decision per run: `BUILD`, `WATCH`, or `SKIP`.

## Run it

```bash
# 0. Always see the plan and cost first (no network)
python3 .agents/skills/emd-hunter/scripts/emd_hunter.py --dry-run

# 1. Default hunt: 28 utility seeds, one batched Labs call, <=25 RDAP checks, SERP for available only
python3 .agents/skills/emd-hunter/scripts/emd_hunter.py

# 2. Targeted hunt with a tighter gate
python3 .agents/skills/emd-hunter/scripts/emd_hunter.py \
  --seeds "iban checker,pdf converter,cron expression generator" \
  --min-volume 800 --max-kd 25 --max-domains 12 --top 5

# 3. Add exact-match expansion on top of the batched ideas call
python3 .agents/skills/emd-hunter/scripts/emd_hunter.py --exact --max-domains 10

# 4. Cheap mode (no SERP spend, LOW confidence ranking)
python3 .agents/skills/emd-hunter/scripts/emd_hunter.py --serp-mode off
```

Output lands in `~/.seo_fleet/emd_hunter/emd_shortlist_<date>.{csv,json}` (never in the repo root). Credentials come from `.env.credentials` (`DATAFORSEO_LOGIN`/`DATAFORSEO_PASSWORD` or `DFS_LOGIN`/`DFS_PASSWORD`); never hardcode them.

## Pipeline (cheap → expensive, each stage gates the next)

| Stage | What | Cost | Gate |
|---|---|---|---|
| 1. Seed expansion | `dataforseo_labs/google/keyword_ideas/live`, one batched call for all seeds (`--exact` adds per-seed `keyword_suggestions`, ~$0.0125 each) | ~$0.07 | volume floor applied server-side |
| 2. Local filter | 2–3 words, contains a utility modifier, slug ≤22 chars, no brand token, difficulty present | free | rejects ~75% |
| 3. Exact volume | `keywords_data/google_ads/search_volume/live` batch — Labs reports the *cluster* volume, so `pdf pdf converter` claims the same 246k as `pdf converter` | ~$0.075/1,000 | below-floor phrases dropped |
| 4. Availability | RDAP via `rdap.org` (no registrar key) for the top N only | free | `available` only |
| 5. SERP weakness | DataForSEO SERP, **available domains only**; `live` default, `queue` for scale | $0.002 / $0.0006 per SERP | top-3 shape |
| 6. EV model + clustering | CTR, RPM, ramp, discount, failure probability; word-order/state variants collapse to one opportunity | free | rank + decision |

Stage 5 uses `serp_vulnerability_score()` from the vendored `scripts/dfs_client.py` (forum/UGC share, title exact-match rate, AIO/local-pack crowding). The client is self-contained: no sibling skill, no spoofed UAs, no search operators (5× billing).

## EV model (defaults, all overridable)

```
p_top3      = clamp(0.85 - 0.007·KD + 0.003·(vuln - 50), 0.05, 0.90)
CTR         = p_top3·0.22 + (1-p_top3)·0.035          # pos 1-3 vs 4-10
CTR        *= 0.75 if AI Overview present              # utilities keep most clicks
RPM         = clamp(CPC · 12, $1.5, $45)               # 1-2% ad CTR, display only
ramp_months = clamp(3 + KD/10, 3, 12)                  # linear ramp to steady state
EV          = (1 - p_fail)·(PV(revenue) - PV(opex)) - setup_cost
setup_cost  = build_hours·hourly_rate + year-1 domain price
p_fail      = 0.15, discount = 10%/yr, horizon = 36 months
```

Each candidate is evaluated three times (base, pessimistic CTR×0.6/RPM×0.6, optimistic CTR×1.3/RPM×1.4) so the output is a **range**, never a point estimate. `EV/hr` divides EV by build hours — the return-on-time number.

Flags that change the economics: `--build-hours`, `--hourly-rate`, `--maintenance-monthly`, `--discount-rate`, `--p-fail`, `--horizon`, `--min-volume`, `--max-kd`, `--min-cpc`, `--tlds`.

## Decision gates (fail closed)

- `SKIP` — domain not available/unknown, or EV ≤ 0 at base assumptions. **Never buy.**
- `WATCH` — positive EV but no SERP evidence, a title-optimized SERP (vulnerability < 40), or two incumbent utility tools in the top 3 (`calculator.net`, `omnicalculator.com`, `smallpdf.com`, …). Do not spend; rerun with `--serp-mode live` or find a weaker keyword.
- `BUILD` — available EMD, SERP vulnerability ≥ 40, fewer than two incumbents in the top 3, EV > 0. This is the only buy signal.

Additional hard rules:

1. **One domain per validated build.** A run may output several BUILD-grade rows; buy exactly one, ship it, and only scale after it ranks. Hoarding 50 domains is the failure mode this skill exists to prevent.
2. **RDAP is availability only, not price.** `TLD_PRICES_USD` is an at-cost estimate; confirm at the registrar before paying. `.io` is ~3× `.com` and often kills the EV.
3. **Brand tokens are rejected** (`shopify`, `excel`, `chatgpt`, …) — UDRP risk and no clean exit.
4. **No AIO veto.** Utility queries still earn clicks under AI Overviews; the 0.75 factor prices the risk instead of discarding the keyword.
5. **One opportunity, not one row.** `ny payroll calculator`, `pay calculator ny` and `nys pay calculator` share a token cluster and collapse to one BUILD; every other row in the cluster is marked `SKIP — same opportunity as …`. Read the top cluster, not the top ten rows.
6. **No fabricated precision.** If a run has no SERP evidence, the verdict is `WATCH`, and the table is labeled low-confidence. Never present a modeled EV as measured revenue. A single SERP snapshot can move the vulnerability score ±10 points between datacenters — re-run before paying for the domain.
7. **One archetype, one site.** If the BUILD rows are state/word variants of one tool (NY/NC/NJ paycheck calculators), build ONE multi-state tool on the strongest domain instead of N state EMDs. `KD = 0` is real, not missing data: it means the top-10 backlink profile is trivially weak (check `avg_backlinks_info` when in doubt).

## After a BUILD verdict

The row already carries the build brief (`tool_type`): inputs → output, no signup, no backend where the tool can be client-side. Ship it, then pre-register the kill rule before launch:

- 30 days: indexed and ≥1 impression/day in GSC, else fix indexability.
- 90 days: top-10 for the exact keyword, else `WATCH` and stop spending.
- 180 days: revenue ≥ 50% of the base steady-state estimate, else kill or pivot the keyword.

Log the outcome; the next run's `--p-fail` and RPM assumptions should reflect measured results, not defaults.

## Tests

```bash
./uv run pytest .agents/skills/emd-hunter/tests -q
```

Covers the CTR curve, RPM clamps, projection ramp, EV bracketing, qualification gates, and RDAP fail-closed classification — all offline.
