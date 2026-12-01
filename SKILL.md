---
name: emd-hunter
description: >-
  Hunt exact-match utility domains that can actually rank and earn, using
  domain-level SERP weakness (root-domain authority of the top 10), realistic
  CTR/RPM assumptions, SERP-overlap clustering, and registrar/wayback vetting.
  Use when asked which micro-tool/utility domain to build or buy, to find
  available keyword domains (calculator/converter/generator/formatter/checker),
  to score domain opportunities by risk-adjusted EV, or to sanity-check a domain
  idea before spending money. Buy-and-hold is rejected by design: the output is
  one build decision, not a domain portfolio.
---

# emd-hunter: domains that can rank, not domains that look easy

**Thesis:** buying and holding EMDs is a losing trade. Using search data to find an available EMD and shipping a single-purpose tool on it is only profitable when the top 10 is *actually* beatable and the monetization matches the keyword's CPC. This skill outputs one decision per run: `BUILD`, `WATCH`, or `SKIP`.

## What v1.1 fixed

| Old assumption | Why it was wrong | v1.1 |
|---|---|---|
| DataForSEO `KD 0` | A page with 11 backlinks can sit on a DR 85 domain (ADP, Forbes) | Root-domain authority for every top-10 result; 8+ giants = SKIP |
| 22% CTR (rank 1-3) | Paid payroll ads + AI Overviews push organic down | 6% blended baseline, multiplied by crowding haircuts |
| Flat `$45` RPM | Adsterra pays $1–$5; premium finance needs 50k sessions | Tiered RPM by CPC: affiliate $35 / AdSense $12 / Adsterra $3 |
| `p_fail` = 15% | Most new EMDs never crack page 1 | 65%, with a 36-month ramp |
| Summing bucketed volume | Rows 1–5 all showed 33,100 | SERP-overlap clustering, cluster volume = bucket max |
| RDAP availability | Proves unregistered, not that it isn't a $2,500 premium | Porkbun price/premium when keys exist, else estimate |
| Nothing | Expired casino PBNs keep a penalty | Wayback CDX spam check before BUILD |

## Run it

```bash
python3 scripts/emd_hunter.py --dry-run            # plan + cost, no network
python3 scripts/emd_hunter.py                      # full run, 8 SERPs max
python3 scripts/emd_hunter.py --cheap-pass         # availability/pricing only
python3 scripts/emd_hunter.py --seeds "iban checker,pdf converter" --max-serp 5
```

Credentials: `DATAFORSEO_LOGIN`/`DATAFORSEO_PASSWORD` (or `DFS_*`) in the environment or `.env.credentials`; set `DATAFORSEO_ENV_DIR` when running from outside the repo. Optional `PORKBUN_API_KEY`/`PORKBUN_SECRET_KEY` for real prices.

Output: `~/.seo_fleet/emd_hunter/emd_shortlist_<date>.{csv,json}`.

## Pipeline (two-stage, cheap first)

| Stage | What | Cost | Gate |
|---|---|---|---|
| 1 | `keyword_ideas/live`, one batched call | ~$0.07 | volume floor |
| 2 | Local filter: 2–3 words, utility modifier, no brand token | free | ~75% rejected |
| 3 | Exact-phrase volume batch | ~$0.075/1k | below-floor dropped |
| 4 | Registrar: Porkbun price/premium, else RDAP + estimate | free | available, ≤ `--max-price`, not premium |
| 5 | SERP top-10 for available only (`--max-serp`) | $0.002 each | — |
| 6 | Authority: 3 bulk Backlinks calls for every organic root domain | ~$0.07 | 8+ giants = SKIP |
| 7 | Wayback CDX spam check | free | spam = SKIP |
| 8 | SERP-overlap clustering + EV | free | BUILD/WATCH/SKIP |

`--cheap-pass` stops after stage 4.

## Model (defaults, all overridable)

```
CTR   = 0.06 × (0.60 if AI Overview) × (0.70 if 3+ paid blocks)
             × (0.40 if answer_box)   × (0.85 if TLD != .com)

RPM   = 35  affiliate_b2b   (CPC >= $8)
      | 12  adsense_finance (CPC >= $2)
      |  3  adsterra_tier1  (CPC <  $2)

ramp  = months 1-3 5% | 4-6 30% | 7-12 75% | 13-36 100%
EV    = (1 - 0.65) × (gross_36m - opex_36m) - setup_cost
```

Weak-spot score (0–100), computed from root-domain authority of the actual top 10:

```
beatable = root RD < 100 OR DR < 30 OR forum/UGC OR keyword missing from <title>
giant    = DR >= 60 OR RD >= 5000

score = 50×(beatable/10) + 20×(1-title_match) + 10 if forum
        + 10 if no AIO + 10 if no answer_box - 10 if paid >= 3

score ×= 0.4 if giants >= 6, × 0.7 if giants >= 4
```

KD is still fetched for reference but **never decides anything**.

## Decision gates (fail closed)

- `SKIP` — domain taken/unknown/premium/over budget, Wayback spam hit, 8+ giants, EV ≤ 0, or ROI < 1× (`--min-roi`).
- `WATCH` — positive EV but no SERP evidence or weak score < 45.
- `BUILD` — available EMD, no spam history, fewer than 8 giants, weak score ≥ 45, EV > 0.

Cluster rule: two keywords sharing **4+ top-10 URLs** are one opportunity. Cluster volume is the bucket maximum, never the sum; non-representative rows are marked `SKIP — same SERP cluster as …`.

## Hard rules

1. **One domain per validated build.** Multiple BUILD rows are variants of one opportunity until proven otherwise.
2. **CPC picks the monetization.** A $11 CPC keyword modeled on Adsterra popunders is fiction; it needs an affiliate/lead-gen offer or it is not worth building.
3. **Registrar price is not optional.** RDAP proves availability only; a premium domain at $2,500 kills the EV.
4. **Wayback or no BUILD.** A previously spammed domain inherits the penalty.
5. **`.com` first.** Non-commercial TLDs take a 15% CTR haircut; finance on `.org` converts worse unless the SERP is already `.org`-dominated.
6. **Seasonality changes launch timing.** Peak/trough ratio ≥ 2.5 flags a seasonal tool; launch 2–3 months before the peak.
7. **Programmatic beats single-page.** State/year/variant keywords get a `high` programmatic flag: one multi-state site beats N state EMDs.
8. **No fabricated precision.** EV is a range (pessimistic/base/optimistic) and a modeled number, not measured revenue. A single SERP snapshot moves the weak score ±10 points; re-run before paying.

## Calibration (90 days)

```bash
python3 scripts/calibrate.py --csv actuals.csv
```

CSV columns: `domain,impressions,clicks,revenue_usd,months_since_launch,monetization`.
It writes `~/.seo_fleet/emd_hunter/calibration.json` with measured `base_ctr`, `p_fail` (share of mature domains under 10 clicks/mo) and per-tier RPM. The hunter loads it automatically; CLI flags still win.

## Tests

```bash
python3 -m pytest tests -q
```

Covers CTR haircuts, tiered RPM, ramp, risk-adjusted EV, giant rejection, beatable BUILD, SERP-overlap clustering, bucket volume, Wayback spam, RDAP fail-closed, Porkbun premium fall-through, seasonality, programmatic flags, calibration, and the vendored DataForSEO client contract. All offline.
