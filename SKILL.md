---
name: emd-hunter
description: >-
  Hunt exact-match utility domains that can actually rank and earn, using
  domain-level SERP weakness (root-domain authority of the top 10), realistic
  Adsterra CTR/RPM assumptions, SERP-overlap clustering, and registrar/wayback
  vetting. Use when asked which micro-tool/utility domain to build or buy, to
  find available keyword domains (calculator/converter/generator/formatter/
  checker), to score domain opportunities by risk-adjusted EV, or to sanity-check
  a domain idea before spending money. Buy-and-hold is rejected by design: the
  output is one build decision, not a domain portfolio.
---

# emd-hunter: domains that can rank, not domains that look easy

**Thesis:** buying and holding EMDs is a losing trade. Using search data to find an available EMD and shipping a single-purpose tool on it is only profitable when the top 10 is *actually* beatable, the query has the right intent, and the monetization matches what the fleet actually runs (**Adsterra**). This skill outputs one decision per run: `BUILD`, `WATCH`, or `SKIP`. Registration is never called.

## What the model refuses to believe

| Trap | Why it is wrong | v1.3 |
|---|---|---|
| DataForSEO `KD 0` | A thin page can sit on a DR 85 domain (ADP, Forbes) | Root-domain authority for every top-10 result; 8+ giants = SKIP |
| 22% CTR (rank 1-3) | Paid blocks + AI Overviews push organic down | 6% blended baseline with crowding haircuts |
| Flat `$45` RPM | Adsterra pays a few dollars, not finance-network rates | Adsterra tiers: Home & Garden $5 / generic $2.5; affiliate $35 only with buyer intent |
| High CPC = affiliate | Employees checking paychecks do not buy payroll SaaS | Buyer-intent token required for the affiliate tier |
| `p_fail` = 15% | Most new EMDs never crack page 1 | 65%, with a 36-month ramp |
| Google answers it itself | Answer boxes and the built-in unit converter take the click | `answer_box` ×0.4, `unit_converter` ×0.3 CTR, both penalized in the weak score |
| Summing bucketed volume | Close variants share one Google Ads bucket | Same-volume variants dedupe; SERP-overlap clusters count the bucket max |
| Availability = buildable | RDAP proves unregistered, not that it is not a premium domain | Cloudflare Registrar check; `domain_premium` is final, never RDAP-retried |
| Registration price only | Year one is not the 36-month cost | `renewal_cost` from Cloudflare drives opex |
| Available = clean | Expired casino PBNs keep a penalty | Wayback CDX spam check |
| Keyword exists | `retail taxes calculator` is the `sales tax` bucket | Core noun must appear in 2 of the top 3; a phrase absent from all top-10 titles keeps the topic at 20% volume |

## Run it

```bash
python3 scripts/emd_hunter.py --dry-run            # plan + cost, no network
python3 scripts/emd_hunter.py --debug-serp         # + raw top-10 evidence
python3 scripts/emd_hunter.py --cheap-pass         # availability/pricing only
python3 scripts/emd_hunter.py --probe              # label a $11 calibration experiment PROBE, not BUILD
python3 scripts/emd_hunter.py --seeds "sod calculator,roof pitch calculator" --max-serp 5
```

Credentials:
- `DATAFORSEO_LOGIN` / `DATAFORSEO_PASSWORD` (or `DFS_*`) in the environment or `.env.credentials`; set `DATAFORSEO_ENV_DIR` when running from outside the repo.
- `CLOUDFLARE_REGISTRAR_API_TOKEN` + `CLOUDFLARE_REGISTRAR_ACCOUNT_ID` (Registrar: Read is enough) — preferred, so the broad account token is never widened. Falls back to `CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID`. Without either it falls back to RDAP + an estimated price.
- The Registrar **Check** endpoint is used only: `POST /accounts/{account_id}/registrar/domain-check`, up to 20 domains per call. It returns `registrable`, `tier`, `reason`, `registration_cost` and `renewal_cost`. Registration is never called.

**Fallback rule:** RDAP is used only when the API fails (missing token, 403, network). A definitive `registrable: false` — including `reason: domain_premium` or `domain_unavailable` — is final. A successful answer that omits a domain means `unsupported`, not "try RDAP".

Output: `~/.seo_fleet/emd_hunter/emd_shortlist_<date>.{csv,json}`.

## Pipeline (two-stage, cheap first)

| Stage | What | Cost | Gate |
|---|---|---|---|
| 1 | `keyword_ideas/live`, one batched call | ~$0.07 | volume floor |
| 2 | Local filter: 2–3 words, utility modifier last, no brand/stopword | free | ~75% rejected |
| 3 | Exact-phrase volume batch | ~$0.075/1k | below-floor dropped |
| 4 | Same-bucket dedupe (close variants) | free | one row per bucket |
| 5 | Cloudflare Registrar check (batch) | free | registrable, standard tier, ≤ `--max-price` |
| 6 | SERP top-10 for available only (advanced endpoint) | $0.002 each | — |
| 7 | Authority: 3 bulk Backlinks calls for every organic root domain | ~$0.07 | 8+ giants = SKIP |
| 8 | Wayback CDX spam check | free | spam = SKIP |
| 9 | Core-noun/phrase check, SERP-overlap clustering, EV | free | BUILD/WATCH/SKIP |

`--cheap-pass` stops after stage 5.

## Model (defaults, all overridable)

```
CTR   = 0.06 × (0.60 if AI Overview) × (0.70 if 3+ paid blocks)
             × (0.40 if answer_box)   × (0.30 if Google unit converter)
             × (0.85 if TLD != .com)

RPM   = 35   affiliate_b2b          CPC >= $8 AND buyer-intent token
      | 5    adsterra_home_garden   home/garden/renovation vocabulary
      | 2.5  adsterra_generic       everything else

ramp   = months 1-3 5% | 4-6 30% | 7-12 75% | 13-36 100%
lag    = 0 by default; `--lag-months N` models a delayed launch
EV     = (1 - 0.65) × (gross_36m - opex_36m) - setup_cost
```

`--probe` never turns a bad domain into a BUILD: it only labels a cheap, gate-passing domain as a calibration experiment when the model EV is negative.

Adsterra has no editorial review wall, so the old AdSense approval lag is gone. The editorial layer is still mandatory — for rankings and trust, not ad approval.

Buyer-intent tokens: `employer business agency company commercial wholesale bulk contractor freelance invoice pricing cost quote hire roi profit`. `tx paycheck calculator` therefore lands in generic Adsterra, not affiliate.

Home & Garden is the one vertical where Adsterra pays materially more. `square footage converter` should be framed as flooring, tile, drywall, paint, sod and mulch presets (with a waste factor), not abstract math — presets change the ad context and open Home Depot / Lowe's / Amazon affiliate links.

Weak-spot score (0–100), computed from root-domain authority of the actual top 10:

```
beatable = root RD < 100 OR DR < 30 OR forum/UGC OR keyword missing from <title>
giant    = DR >= 60 OR RD >= 5000
indie    = a top-5 root with 0 < DR < 30 and RD < 500 (proof Google rewards standalone tools)

score = 50×(beatable/10) + 20×(1-title_match) + 10 if forum
        + 10 if no AIO + 10 if no answer_box - 10 if paid >= 3
        - 10 if unit converter
        + 10 if indie + 5 if 2+ stale titles + 5 if 3+ bloated titles

score ×= 0.4 if giants >= 6, × 0.7 if giants >= 4
```

KD is fetched for reference but **never decides anything**.

## Decision gates (fail closed)

- `SKIP` — domain taken/unknown/premium/unsupported/over budget, Wayback spam hit, core noun missing from 2 of the top 3, 8+ giants, EV ≤ 0, or ROI < 1× (`--min-roi`).
- `WATCH` — positive EV but no SERP evidence or weak score < 45.
- `PROBE` — only with `--probe`: passes domain/spam/synonym/giant/weak gates but EV < 0 or ROI < 1×. This is a deliberate $11 data-buying experiment; its value is measured CTR/RPM, not modeled profit.
- `BUILD` — registrable standard domain, no spam history, core noun confirmed, fewer than 8 giants, weak score ≥ 45, EV > 0.

Cluster rule: two keywords sharing **4+ top-10 publisher domains** are one opportunity. Cluster volume is the bucket maximum, never the sum; non-representative rows are marked `SKIP — same SERP cluster as …`.

## Hard rules

1. **One domain per validated build.** Multiple BUILD rows are variants of one opportunity until proven otherwise.
2. **Intent picks the monetization.** A consumer query is display-capped even when CPC is $25. Affiliate only with buyer intent.
3. **Registrar price is not optional.** Both `registration_cost` and `renewal_cost`; a premium domain at $2,500 kills the EV.
4. **Wayback or no BUILD.** A previously spammed domain inherits the penalty.
5. **`.com` first.** Non-commercial TLDs take a 15% CTR haircut.
6. **No synonym buckets.** Core noun missing from 2 of the top 3 = SKIP. Phrase missing from all top-10 titles = volume ×0.2.
7. **No YMYL defaults.** Seeds are trades, micro-ops and Home & Garden: weaker SERPs, no E-E-A-T wall, natural affiliate angles.
8. **No cross-linking between EMDs.** Google's scaled-content-abuse policy treats a templated multi-domain network as one site with hidden scale. No shared "our other calculators" footer; every domain isolated.
9. **Launch lean.** One excellent interactive tool + 5–10 genuinely distinct guides. Do not publish 50–200 programmatic sub-pages on a brand-new domain; the weakest link drags the whole site. Expand only after GSC shows real impressions and clicks, and pass the row-uniqueness test: strip the entity name from two siblings — if no unique formula, table or constant remains, merge them.
10. **Month-6 kill switch.** Below 500 monthly GSC impressions at month 6 with no upward slope → disable auto-renew in Cloudflare and move on. When one domain gains traction, spend the next 10 hours on *that* domain, not on domain #5.
11. **Computation above the fold.** Render a working tool (with a realistic SSR worked example) at the top of the viewport; never bury it under an intro. All interaction client-side, zero network round-trips.
12. **Distribution is part of the build.** IndexNow on deploy, an embeddable iframe with attribution, and URL-encoded inputs with a copy-link result.
13. **No fabricated precision.** EV is a range and a modeled number, not measured revenue. A single SERP snapshot moves the weak score ±10; re-run before paying.

## Calibration (60–90 days)

```bash
python3 scripts/calibrate.py --csv actuals.csv
```

CSV columns: `domain,impressions,clicks,revenue_usd,months_since_launch,monetization`.
Writes `~/.seo_fleet/emd_hunter/calibration.json` with measured `base_ctr`, `p_fail` (share of mature domains under 10 clicks/mo) and per-tier RPM. The hunter loads it automatically; CLI flags still win.

## Tests

```bash
python3 -m pytest tests -q
```

Covers CTR haircuts (including Google's unit converter), intent-aware Adsterra tiers, ramp, lag, risk-adjusted EV, renewal-cost opex, giant rejection, indie bonus, synonym detection, stale/bloated titles, beatable BUILD, SERP-overlap clustering, bucket volume, Wayback spam, RDAP fail-closed, Cloudflare registrability/tier/reason/price, the no-RDAP-after-definitive-answer rule, token preference, seasonality, programmatic flags, calibration, and the vendored DataForSEO client contract. All offline.
