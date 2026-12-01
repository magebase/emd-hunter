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

**Thesis:** buying and holding EMDs is a losing trade. Using search data to find an available EMD and shipping a single-purpose tool on it is only profitable when the top 10 is *actually* beatable and the monetization matches the query's intent. This skill outputs one decision per run: `BUILD`, `WATCH`, or `SKIP`. Registration is never called.

## What the model refuses to believe

| Trap | Why it is wrong | v1.2 |
|---|---|---|
| DataForSEO `KD 0` | A thin page can sit on a DR 85 domain (ADP, Forbes) | Root-domain authority for every top-10 result; 8+ giants = SKIP |
| 22% CTR (rank 1-3) | Paid blocks + AI Overviews push organic down | 6% blended baseline with crowding haircuts |
| Flat `$45` RPM | Adsterra pays $1–$5; premium finance needs scale | Tiered RPM: buyer affiliate $35 / AdSense $12 / Adsterra $3 |
| High CPC = affiliate | Employees checking paychecks do not buy payroll SaaS | Buyer-intent token required for the `$35` tier; otherwise AdSense capped |
| `p_fail` = 15% | Most new EMDs never crack page 1 | 65%, with a 36-month ramp |
| AdSense from day one | Calculator-only sites fail "low value content" review | 2-month monetization lag until `--adsense-approved` |
| Summing bucketed volume | Close variants share one Google Ads bucket | Same-volume variants dedupe; SERP-overlap clusters count the bucket max |
| Availability = buildable | RDAP proves unregistered, not that it is not a premium domain | Cloudflare Registrar check (registrable, tier, price) |
| Available = clean | Expired casino PBNs keep a penalty | Wayback CDX spam check |
| Keyword exists | `retail taxes calculator` is the `sales tax` bucket | Core noun missing from every top-3 title = SKIP; phrase missing from all top-10 titles = volume ×0.2 |

## Run it

```bash
python3 scripts/emd_hunter.py --dry-run            # plan + cost, no network
python3 scripts/emd_hunter.py --debug-serp         # + raw top-10 evidence
python3 scripts/emd_hunter.py --cheap-pass         # availability/pricing only
python3 scripts/emd_hunter.py --seeds "roof pitch calculator,wire gauge calculator" --max-serp 5
```

Credentials:
- `DATAFORSEO_LOGIN` / `DATAFORSEO_PASSWORD` (or `DFS_*`) in the environment or `.env.credentials`; set `DATAFORSEO_ENV_DIR` when running from outside the repo.
- `CLOUDFLARE_REGISTRAR_API_TOKEN` + `CLOUDFLARE_REGISTRAR_ACCOUNT_ID` (Registrar: Read is enough) — preferred, so the broad account token is never widened. Falls back to `CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID`. Without either it falls back to RDAP + an estimated price.
- The Registrar **Check** endpoint is used only: `POST /accounts/{account_id}/registrar/domain-check`, up to 20 domains per call, `registrable` / `tier` / `pricing.registration_cost`. Registration is never called.

Output: `~/.seo_fleet/emd_hunter/emd_shortlist_<date>.{csv,json}`.

## Pipeline (two-stage, cheap first)

| Stage | What | Cost | Gate |
|---|---|---|---|
| 1 | `keyword_ideas/live`, one batched call | ~$0.07 | volume floor |
| 2 | Local filter: 2–3 words, utility modifier last, no brand/stopword | free | ~75% rejected |
| 3 | Exact-phrase volume batch | ~$0.075/1k | below-floor dropped |
| 4 | Same-bucket dedupe (close variants) | free | one row per bucket |
| 5 | Registrar: Cloudflare check (batch), RDAP fallback | free | registrable, not premium, ≤ `--max-price` |
| 6 | SERP top-10 for available only (advanced endpoint) | $0.002 each | — |
| 7 | Authority: 3 bulk Backlinks calls for every organic root domain | ~$0.07 | 8+ giants = SKIP |
| 8 | Wayback CDX spam check | free | spam = SKIP |
| 9 | Core-noun + phrase check, SERP-overlap clustering, EV | free | BUILD/WATCH/SKIP |

`--cheap-pass` stops after stage 5.

## Model (defaults, all overridable)

```
CTR   = 0.06 × (0.60 if AI Overview) × (0.70 if 3+ paid blocks)
             × (0.40 if answer_box)   × (0.85 if TLD != .com)

RPM   = 35  affiliate_b2b    CPC >= $8 AND buyer-intent token
      | 12  adsense_finance  CPC >= $2, or CPC >= $8 with consumer intent
      |  3  adsterra_tier1   CPC <  $2

ramp   = months 1-3 5% | 4-6 30% | 7-12 75% | 13-36 100%
lag    = 2 months for adsense_finance until `--adsense-approved`
EV     = (1 - 0.65) × (gross_36m - opex_36m) - setup_cost
```

Buyer-intent tokens: `employer business agency company commercial wholesale bulk contractor freelance invoice pricing cost quote hire roi profit`. `tx paycheck calculator` therefore lands in AdSense, not affiliate.

Weak-spot score (0–100), computed from root-domain authority of the actual top 10:

```
beatable = root RD < 100 OR DR < 30 OR forum/UGC OR keyword missing from <title>
giant    = DR >= 60 OR RD >= 5000
indie    = a top-5 root with 0 < DR < 30 and RD < 500 (proof Google rewards standalone tools)

score = 50×(beatable/10) + 20×(1-title_match) + 10 if forum
        + 10 if no AIO + 10 if no answer_box - 10 if paid >= 3
        + 10 if indie + 5 if 2+ stale titles + 5 if 3+ bloated titles

score ×= 0.4 if giants >= 6, × 0.7 if giants >= 4
```

KD is fetched for reference but **never decides anything**.

## Decision gates (fail closed)

- `SKIP` — domain taken/unknown/premium/over budget, Wayback spam hit, core noun missing from the top 3, 8+ giants, EV ≤ 0, or ROI < 1× (`--min-roi`).
- `WATCH` — positive EV but no SERP evidence or weak score < 45.
- `BUILD` — registrable EMD, no spam history, top-3 titles contain the core noun, fewer than 8 giants, weak score ≥ 45, EV > 0.

Cluster rule: two keywords sharing **4+ top-10 publisher domains** are one opportunity. Cluster volume is the bucket maximum, never the sum; non-representative rows are marked `SKIP — same SERP cluster as …`.

## Hard rules

1. **One domain per validated build.** Multiple BUILD rows are variants of one opportunity until proven otherwise.
2. **Intent picks the monetization.** A consumer query is capped at display RPM even when CPC is $25.
3. **Registrar price is not optional.** RDAP proves availability only; a premium domain at $2,500 kills the EV.
4. **Wayback or no BUILD.** A previously spammed domain inherits the penalty.
5. **`.com` first.** Non-commercial TLDs take a 15% CTR haircut.
6. **No synonym buckets.** If the top 3 titles all target a different core noun, the volume is not yours: SKIP. If the phrase itself appears in no top-10 title (`concrete figuring calculator`), the bucket volume is discounted to 20% instead of trusted.
7. **No YMYL defaults.** Seeds are trades, micro-ops and hobbies: weaker SERPs, no E-E-A-T wall, natural affiliate angles. Trade calculators (concrete, roof pitch, wire gauge) are still `calculator` queries and are not immune to Google's own answer boxes; the crowding haircut applies.
8. **No cross-linking between EMDs.** Google's scaled-content-abuse policy treats a templated multi-domain network as one site with hidden scale. Keep domains isolated, write genuinely unique state/variant data, and never ship a shared "our other calculators" footer.
9. **AdSense takes time.** A tool page alone is "low value content" to reviewers; plan an editorial layer (formula, worked examples, 10–15 guides, About/Contact/Privacy/Methodology) and the 2-month lag.
10. **Distribution is part of the build.** IndexNow on deploy, an embeddable iframe with attribution, and URL-encoded inputs with a copy-link result. These produce early traffic and natural referring domains without outreach.
11. **No fabricated precision.** EV is a range and a modeled number, not measured revenue. A single SERP snapshot moves the weak score ±10; re-run before paying.

## Calibration (90 days)

```bash
python3 scripts/calibrate.py --csv actuals.csv
```

CSV columns: `domain,impressions,clicks,revenue_usd,months_since_launch,monetization`.
Writes `~/.seo_fleet/emd_hunter/calibration.json` with measured `base_ctr`, `p_fail` (share of mature domains under 10 clicks/mo) and per-tier RPM. The hunter loads it automatically; CLI flags still win.

## Tests

```bash
python3 -m pytest tests -q
```

Covers CTR haircuts, tiered/intent-aware RPM, ramp, lag, risk-adjusted EV, giant rejection, indie bonus, synonym detection, stale/bloated titles, beatable BUILD, SERP-overlap clustering, bucket volume, Wayback spam, RDAP fail-closed, Cloudflare registrability/tier/price and token preference, seasonality, programmatic flags, calibration, and the vendored DataForSEO client contract. All offline.
