# emd-hunter

Find exact-match utility domains that can actually rank and earn, ranked by risk-adjusted expected value with a 36-month revenue projection.

Stdlib only (`urllib`). DataForSEO for keyword/SERP/authority data, Cloudflare Registrar for availability and price, Wayback CDX for spam history.

## Thesis

Buy-and-hold EMDs is a losing trade. Hunt-and-build works only when the top 10 is genuinely beatable, the query has the right intent, and the monetization reflects reality: **Adsterra**, then a premium network only after traffic qualifies. One decision per run: `BUILD`, `WATCH`, `PROBE`, or `SKIP`.

## Quick start

```bash
python3 scripts/emd_hunter.py --dry-run
python3 scripts/emd_hunter.py --max-serp 8 --debug-serp --tag "dec-2026-core"
python3 scripts/emd_hunter.py --cheap-pass
python3 scripts/emd_hunter.py --probe
python3 scripts/emd_hunter.py --lane b2b --probe
python3 scripts/emd_hunter.py --lane archetype --clickstream-top 10
python3 scripts/emd_hunter.py --sites "eforms.com,template.net" --archetypes document
python3 scripts/emd_hunter.py --pmd-suffixes kit,hub,hq,desk,pro,base
python3 scripts/emd_hunter.py --owned-domain figiva.com --seeds "invoice template" --archetypes document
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
      | 3  adsterra      (US banner/native; topic does not change Adsterra's price)

archetype revenue (overrides RPM; no graduation):
  document    $0.09/click   1% paid export x $9
  directory   $0.60/click   2% quote x $30, capped at 30 leads/mo ($900)
  comparison  $0.75/click   1.5% affiliate x $50
  lookup      $0.30/click   1.5% part affiliate x $20
  display     RPM path

graduation: once month >= 4 AND clicks >= 5,000, latch to
            10 Home & Garden / 6 general (Journey by Mediavine tier)

ramp  = 1-3 mo 5% | 4-6 mo 30% | 7-12 mo 75% | 13-36 mo 100%
EV    = (1 - 0.65) × (gross_36m - opex) - setup

owned hub (--owned-domain):
  no domain cost, p_fail 0.35, CTR ×1.3
  BUILD-OWNED when owned EV > EMD EV and >= --min-roi

exit multiple: --exit-multiple N adds N × final-month revenue (clean monetization only)
paid density: 3+ ads ×0.7 display | ×0.9 directory/comparison
forum top-3: +5 weak score
year in keyword: SKIP
```

Availability comes before clickstream spend: a free DNS NS prefilter screens up to `--max-check` names, RDAP/Cloudflare confirms the survivors, and only available names are priced with clickstream. `--cheap-pass` stops after this stage.

Google Ads volume is not demand. `square footage converter` shows 201,000 in Google Ads and **183** in DataForSEO's clickstream panel (2026-12-01); the 201k is a synonym bucket. The hunter therefore runs a clickstream finalist gate (~$0.09/keyword, top `--clickstream-top` with up to `--clickstream-checks` attempts) before Registrar and SERP spend. A candidate whose clickstream volume is below the floor is skipped with the Google Ads bucket recorded. `--no-clickstream` is for dry model runs only; no unchecked bucket can reach BUILD.

Adsterra's auction is GEO/device/format/CPA driven, so there is no Home & Garden premium on Adsterra itself. The contextual upside arrives only after qualifying for a premium network: Journey by Mediavine (5,000 Tier-1 sessions, 4-month domain, GA4), Raptive (25,000 pageviews), Full Mediavine ($5,000/year revenue). Verify thresholds at application time. Graduation also has a volume floor: at 6% CTR, 5,000 clicks needs ~83,000 monthly searches (139,000 with an AI Overview); smaller EMDs stay on $3 Adsterra.

SERP weakness is domain-level: every top-10 root domain is checked for referring domains and rank (3 bulk Backlinks calls). 8+ DR 60+ giants is an automatic SKIP; the weak score rewards low-authority slots, forum results, missing title matches, an indie tool in the top 5, and stale/bloated titles, while penalizing AI Overviews, answer boxes, Google's unit converter and paid-heavy SERPs. Government/numbered forms are free, so `i94 form` and `ds-11 form` stay on the display path; the document model needs an artifact (`invoice`, `waiver`, `lease`, `nda`, `resume`) or a template/checklist/tracker/spreadsheet/printable.

Availability comes from the Cloudflare Registrar **Check** endpoint (registrable, tier, reason, registration and renewal price; 20 domains per call). Registration is never called. A definitive `registrable: false` — including `domain_premium` — is final; RDAP is attempted only after an API/auth failure. Without a registrar-scoped token the hunter falls back to RDAP and an estimated price.

`retail taxes calculator` is rejected as a synonym bucket when the core noun is missing from 2 of the top 3 titles. A phrase that appears in no top-10 title (`concrete figuring calculator`) keeps the topic but has its bucket volume discounted to 20%. Clustering is SERP-overlap (4+ shared top-10 publisher domains), and a cluster counts its volume once (bucket max), never the sum of Google's bucketed variants.

Three archetype sweeps on 2026-12-01 found every available `.com` at scale already taken: 970 candidates -> 935 exact -> 10 clickstream-valid -> 0 available. The binding constraint is domain inventory, not scoring. `--owned-domain` compares the same page on an existing hub (no purchase, lower `p_fail`) and emits `BUILD-OWNED` when that wins.

SERP snapshots are unstable. The hunter fetches **3 live samples** (`--serp-samples`), scores the worst, and marks the row `WATCH` when the weak score moves >= 20 points or the giant count moves >= 3. Two or more giants in positions 1-3 cut the weak score by 30%; a slug over 24 characters is skipped as a mobile-SERP liability. On 2026-12-01 `ats friendly resume template` scored 65.6 / 41.6 / 65.6 with 4-5 giants; an earlier single snapshot showed 8 giants, which is exactly why one snapshot is not a buy signal.

## Gates

- SKIP: unavailable, premium, unsupported, over budget, Wayback spam, synonym bucket, 8+ giants, EV ≤ 0, ROI < 1×
- WATCH: no SERP evidence or weak score < 45
- PROBE (`--probe`): gate-passing domain with negative modeled EV, bought only for calibration data
- BUILD: registrable standard domain, no spam history, beatable SERP, positive EV
- BUILD-OWNED: `--owned-domain` set and the owned-hub EV beats the EMD with no domain purchase

## Launch rules

One interactive tool with computation above the fold + 5–10 distinct guides. No 50–200 templated sub-pages on a young domain; expand after real GSC impressions and clicks. Month-6 kill switch: under 500 impressions with no upward slope → disable auto-renew. When a domain works, expand that domain instead of registering another.

Monetize the output too: a $3–5 branded PDF estimate or material shopping list, plus dynamic material-quantity affiliate links. Install GA4 on day 1, add `WebApplication` JSON-LD and a pre-calculated reference table, defer ad scripts and lock ad container heights to protect CLS/INP.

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
