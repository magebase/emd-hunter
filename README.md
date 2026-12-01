# emd-hunter

Find exact-match utility domains that can actually rank and earn, ranked by risk-adjusted expected value with a 36-month revenue projection.

Stdlib only (`urllib`). DataForSEO for keyword/SERP/authority data, Cloudflare Registrar for availability and price, Wayback CDX for spam history.

## Thesis

Buy-and-hold EMDs is a losing trade. Hunt-and-build works only when the top 10 is genuinely beatable, the query has the right intent, and the monetization matches what the fleet runs: **Adsterra**. One decision per run: `BUILD`, `WATCH`, or `SKIP`.

## Quick start

```bash
python3 scripts/emd_hunter.py --dry-run
python3 scripts/emd_hunter.py --max-serp 8 --debug-serp
python3 scripts/emd_hunter.py --cheap-pass
python3 scripts/emd_hunter.py --probe   # calibration probe, not a positive-EV build
python3 scripts/calibrate.py --csv actuals.csv
```

Credentials:
- `DATAFORSEO_LOGIN` / `DATAFORSEO_PASSWORD` (or `DFS_*`) in the environment or `.env.credentials`; `DATAFORSEO_ENV_DIR` points at the file's folder when running outside the repo.
- `CLOUDFLARE_REGISTRAR_API_TOKEN` + `CLOUDFLARE_REGISTRAR_ACCOUNT_ID` (Registrar: Read is enough), falling back to `CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID`. A Workers-only token returns 403 and the run falls back to RDAP + an estimated price.

Output: `~/.seo_fleet/emd_hunter/emd_shortlist_<date>.{csv,json}`.

## Model

```
CTR   = 0.06 × (0.60 if AI Overview) × (0.70 if 3+ paid blocks)
             × (0.40 if answer_box)   × (0.30 if Google unit converter)
             × (0.85 if TLD != .com)

RPM   = 35 affiliate_b2b (CPC >= $8 AND buyer intent)
      | 5  adsterra_home_garden
      | 2.5 adsterra_generic

ramp  = 1-3 mo 5% | 4-6 mo 30% | 7-12 mo 75% | 13-36 mo 100%
EV    = (1 - 0.65) × (gross_36m - opex) - setup
```

SERP weakness is domain-level: every top-10 root domain is checked for referring domains and rank (3 bulk Backlinks calls). 8+ DR 60+ giants is an automatic SKIP; the weak score rewards low-authority slots, forum results, missing title matches, an indie tool in the top 5, and stale/bloated titles, while penalizing AI Overviews, answer boxes, Google's unit converter and paid-heavy SERPs.

Availability comes from the Cloudflare Registrar **Check** endpoint (registrable, tier, reason, registration and renewal price; 20 domains per call). Registration is never called. A definitive `registrable: false` — including `domain_premium` — is final; RDAP is attempted only after an API/auth failure. Without a registrar-scoped token the hunter falls back to RDAP and an estimated price.

`retail taxes calculator` is rejected as a synonym bucket when the core noun is missing from 2 of the top 3 titles. A phrase that appears in no top-10 title (`concrete figuring calculator`) keeps the topic but has its bucket volume discounted to 20%. Clustering is SERP-overlap (4+ shared top-10 publisher domains), and a cluster counts its volume once (bucket max), never the sum of Google's bucketed variants.

## Gates

- SKIP: unavailable, premium, unsupported, over budget, Wayback spam, synonym bucket, 8+ giants, EV ≤ 0, ROI < 1×
- WATCH: no SERP evidence or weak score < 45
- PROBE (`--probe`): gate-passing domain with negative modeled EV, bought only for calibration data
- BUILD: registrable standard domain, no spam history, beatable SERP, positive EV

## Launch rules

One interactive tool with computation above the fold + 5–10 distinct guides. No 50–200 templated sub-pages on a young domain; expand after real GSC impressions and clicks. Month-6 kill switch: under 500 impressions with no upward slope → disable auto-renew. When a domain works, expand that domain instead of registering another.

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
