# emd-hunter

Find exact-match utility domains worth building, ranked by expected value with a month-by-month revenue and ROI projection.

This is the standalone skill repo. The script is stdlib-only (`urllib`), needs no SDK, and talks to DataForSEO for keyword/SERP data and to RDAP (free) for domain availability.

## Thesis

Buying and holding EMDs is a losing trade: Google removed the EMD ranking boost, parked domains earn nothing, and renewal fees compound. The profitable play is to use search data to find an available EMD and ship a single-purpose tool on it the same week. This skill outputs one decision per run: `BUILD`, `WATCH`, or `SKIP`.

## Quick start

```bash
python3 scripts/emd_hunter.py --dry-run          # plan + cost, no network
python3 scripts/emd_hunter.py                    # default 28 utility seeds
python3 scripts/emd_hunter.py --seeds "iban checker,pdf converter" --max-domains 10
```

Credentials come from the environment or `.env.credentials` (`DATAFORSEO_LOGIN`/`DATAFORSEO_PASSWORD` or `DFS_LOGIN`/`DFS_PASSWORD`). Never hardcode them.

Output: `~/.seo_fleet/emd_hunter/emd_shortlist_<date>.{csv,json}`.

## Pipeline

1. `keyword_ideas/live` — one batched call for all seeds (~$0.07).
2. Local filter — 2–3 words, utility modifier, no brand token, difficulty present.
3. Exact-phrase volume — Keywords Data batch; Labs reports cluster volume, which overstates variants by 10–100×.
4. RDAP availability — free, fail closed on rate limits.
5. SERP weakness — paid, available domains only; queue mode is 3× cheaper for scale.
6. EV model + clustering — state/word variants collapse to one opportunity.

## EV model

```
p_top3      = clamp(0.85 - 0.007*KD + 0.003*(vuln - 50), 0.05, 0.90)
CTR         = p_top3*0.22 + (1-p_top3)*0.035
CTR        *= 0.75 if AI Overview present
RPM         = clamp(CPC * 12, $1.5, $45)
ramp_months = clamp(3 + KD/10, 3, 12)
EV          = (1 - p_fail)*(PV(revenue) - PV(opex)) - setup_cost
p_fail      = 0.15, discount = 10%/yr, horizon = 36 months
```

Every candidate is evaluated base / pessimistic (CTR×0.6, RPM×0.6) / optimistic (CTR×1.3, RPM×1.4), so the answer is a range. `EV/hr` is the return on build time.

## Install for every harness

```bash
ln -sfn ~/skills/emd-hunter ~/.agents/skills/emd-hunter
ln -sfn ~/skills/emd-hunter ~/.claude/skills/emd-hunter
ln -sfn ~/skills/emd-hunter ~/.codex/skills/emd-hunter
ln -sfn ~/skills/emd-hunter ~/.gemini/skills/emd-hunter
ln -sfn ~/skills/emd-hunter ~/.cursor/skills/emd-hunter
```

## Tests

```bash
python3 -m pytest tests -q
```

Covers the CTR curve, RPM clamps, projection ramp, EV bracketing, qualification gates, RDAP fail-closed classification, cluster collapse, and the vendored DataForSEO client contract. All offline.

## License

MIT.
