# emd-hunter

Find exact-match utility domains that can actually rank and earn, ranked by risk-adjusted expected value with a 36-month revenue projection.

Stdlib only (`urllib`). DataForSEO for keyword/SERP/authority data, RDAP or Porkbun for availability, Wayback CDX for spam history.

## Thesis

Buy-and-hold EMDs is a losing trade. Hunt-and-build works only when the top 10 is genuinely beatable and the monetization matches the keyword's CPC. One decision per run: `BUILD`, `WATCH`, or `SKIP`.

## Quick start

```bash
python3 scripts/emd_hunter.py --dry-run
python3 scripts/emd_hunter.py --max-serp 8
python3 scripts/emd_hunter.py --cheap-pass
python3 scripts/calibrate.py --csv actuals.csv
```

Credentials: `DATAFORSEO_LOGIN`/`DATAFORSEO_PASSWORD` (or `DFS_*`) in the environment or `.env.credentials`; `DATAFORSEO_ENV_DIR` points at the file's folder when running outside the repo. Optional `PORKBUN_API_KEY`/`PORKBUN_SECRET_KEY`.

Output: `~/.seo_fleet/emd_hunter/emd_shortlist_<date>.{csv,json}`.

## Model

```
CTR   = 0.06 × (0.60 if AI Overview) × (0.70 if 3+ paid blocks)
             × (0.40 if answer_box)   × (0.85 if TLD != .com)

RPM   = 35 affiliate_b2b (CPC >= $8) | 12 adsense_finance (CPC >= $2) | 3 adsterra_tier1

ramp  = 1-3 mo 5% | 4-6 mo 30% | 7-12 mo 75% | 13-36 mo 100%
EV    = (1 - 0.65) × (gross_36m - opex) - setup_cost
```

SERP weakness is domain-level: every top-10 root domain is checked for referring domains and rank (3 bulk Backlinks calls). 8+ DR 60+ giants is an automatic SKIP; the weak score rewards low-authority slots, forum results, missing title matches, and penalizes AI Overviews, answer boxes, and paid-heavy SERPs.

Clustering is SERP-overlap (4+ shared top-10 URLs), and a cluster counts its volume once (bucket max), never the sum of Google's bucketed variants.

## Gates

- SKIP: unavailable, premium, over budget, Wayback spam, 8+ giants, EV ≤ 0
- WATCH: no SERP evidence or weak score < 45
- BUILD: available, no spam history, beatable SERP, positive EV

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

## License

MIT.
