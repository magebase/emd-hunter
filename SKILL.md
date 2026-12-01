---
name: emd-hunter
description: >-
  Hunt exact-match utility domains that can actually rank and earn, using
  domain-level SERP weakness (root-domain authority of the top 10), realistic
  Adsterra economics with a premium-network graduation ramp, SERP-overlap
  clustering, and registrar/wayback vetting. Use when asked which micro-tool/
  utility domain to build or buy, to find available keyword domains (calculator/
  converter/generator/formatter/checker), to score domain opportunities by
  risk-adjusted EV, or to sanity-check a domain idea before spending money.
  Buy-and-hold is rejected by design: the output is one build decision, not a
  domain portfolio.
---

# emd-hunter: domains that can rank, not domains that look easy

**Thesis:** buying and holding EMDs is a losing trade. Using search data to find an available EMD and shipping a single-purpose tool on it is only profitable when the top 10 is *actually* beatable, the query has the right intent, and the monetization reflects what the fleet runs (**Adsterra**, then a premium network only after traffic qualifies). This skill outputs one decision per run: `BUILD`, `WATCH`, `PROBE`, or `SKIP`. Registration is never called.

## What the model refuses to believe

| Trap | Why it is wrong | v1.4 |
|---|---|---|
| DataForSEO `KD 0` | A thin page can sit on a DR 85 domain (ADP, Forbes) | Root-domain authority for every top-10 result; 8+ giants = SKIP |
| 22% CTR (rank 1-3) | Paid blocks + AI Overviews push organic down | 6% blended baseline with crowding haircuts |
| Flat `$45` RPM | Adsterra pays a few dollars, not finance-network rates | One Adsterra tier: **$3.00** US banner/native; $2.50–$3.50 is the realistic band |
| Adsterra pays a topic premium | Its auction is GEO/device/format/CPA driven, not contextual | No Home & Garden RPM split. H&G framing is for affiliate links and **post-graduation** RPMs only |
| Graduation never happens | Winning sites leave Adsterra at 5,000 Tier-1 sessions | Latch to **$10 H&G / $6 general** once month ≥ 4 and clicks ≥ 5,000 |
| High CPC = affiliate | Employees checking paychecks do not buy payroll SaaS | Buyer-intent token required for the `$35` tier |
| `p_fail` = 15% | Most new EMDs never crack page 1 | 65%, with a 36-month ramp |
| Google answers it itself | Answer boxes and the built-in unit converter take the click | `answer_box` ×0.4, `unit_converter` ×0.3 CTR, both penalized in the weak score |
| Summing bucketed volume | Close variants share one Google Ads bucket | Same-volume variants dedupe; SERP-overlap clusters count the bucket max |
| Availability = buildable | RDAP proves unregistered, not that it is not a premium domain | Cloudflare Registrar check; `domain_premium` is final, never RDAP-retried |
| Registration price only | Year one is not the 36-month cost | `renewal_cost` from Cloudflare drives opex |
| Available = clean | Expired casino PBNs keep a penalty | Wayback CDX spam check |
| Keyword exists | `retail taxes calculator` is the `sales tax` bucket | Core noun must appear in 2 of the top 3; a phrase absent from all top-10 titles keeps the topic at 20% volume |
| Google Ads volume is demand | Buckets merge synonyms: `square footage converter` shows 201,000 in Google Ads and **183** in clickstream | Clickstream finalist gate; no BUILD on Google Ads volume alone |
| Calculators are the only EMD | At real volumes, a 72k-search checker still pays ~$7/mo on Adsterra | Archetype split: document exports, directory leads, comparison affiliate |

## Run it

```bash
python3 scripts/emd_hunter.py --dry-run                 # plan + cost, no network
python3 scripts/emd_hunter.py --debug-serp              # + raw top-10 evidence
python3 scripts/emd_hunter.py --cheap-pass              # availability/pricing only
python3 scripts/emd_hunter.py --probe --tag "dec-2026-core"   # label a $11 data probe
python3 scripts/emd_hunter.py --lane b2b --probe        # buyer-intent seeds, $35 affiliate tier
python3 scripts/emd_hunter.py --lane archetype --clickstream-top 10   # templates, directories, comparisons
python3 scripts/emd_hunter.py --lane lead_gen --exact --max-check 100   # 150-2,500/mo local/B2B service leads
python3 scripts/emd_hunter.py --sites "eforms.com,template.net" --archetypes document   # real operator queries
python3 scripts/emd_hunter.py --serp-samples 3 --debug-serp   # audit snapshot variance before buying
python3 scripts/emd_hunter.py --pmd-suffixes kit,hub,hq,desk,pro,base --pmd-top 20   # partial-match domains
python3 scripts/emd_hunter.py --seeds "roof pitch calculator" --max-serp 5
```

Credentials:
- `DATAFORSEO_LOGIN` / `DATAFORSEO_PASSWORD` (or `DFS_*`) in the environment or `.env.credentials`; set `DATAFORSEO_ENV_DIR` when running from outside the repo.
- `CLOUDFLARE_REGISTRAR_API_TOKEN` + `CLOUDFLARE_REGISTRAR_ACCOUNT_ID` (Registrar: Read is enough) — preferred, so the broad account token is never widened. Falls back to `CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID`. Without either it falls back to RDAP + an estimated price.
- The Registrar **Check** endpoint is used only: `POST /accounts/{account_id}/registrar/domain-check`, up to 20 domains per call. It returns `registrable`, `tier`, `reason`, `registration_cost` and `renewal_cost`. Registration is never called.

**Registrar credentials:** `CLOUDFLARE_API_TOKEN` (Registrar: Read) plus `CLOUDFLARE_ACCOUNT_ID` in the environment or `.env.credentials`. The account ID is not secret; without it the client reports "no credentials" and falls back to RDAP estimates. Verified 2026-12-01: the existing user token returns exact registration/renewal prices and `domain_unavailable` for taken names.

**Fallback rule:** RDAP is used only when the API fails (missing token, 403, network). A definitive `registrable: false` — including `reason: domain_premium` or `domain_unavailable` — is final. A successful answer that omits a domain means `unsupported`, not "try RDAP".

Output: `~/.seo_fleet/emd_hunter/emd_shortlist_<date>.{csv,json}`. The JSON carries `generated_at`, `tag` and a note for the December 2026 core-update window; use `--tag` on every run and mirror it as a GSC annotation.

## Pipeline (two-stage, cheap first)

| Stage | What | Cost | Gate |
|---|---|---|---|
| 1 | `keyword_ideas/live`, one batched call | ~$0.07 | volume floor |
| 2 | Local filter: 2–3 words, utility modifier last, no brand/stopword | free | ~75% rejected |
| 3 | Exact-phrase volume batch | ~$0.075/1k | below-floor dropped |
| 4 | Same-bucket dedupe (close variants) | free | one row per bucket |
| 5 | **DNS NS prefilter** for up to `--max-check` names (default 80) | free | registered names dropped before RDAP/clickstream |
| 6 | Cloudflare Registrar check (batch) | free | registrable, standard tier, ≤ `--max-price` |
| 6b | **PMD generation** for taken exact names (`--pmd-suffixes kit,hub,hq,desk,pro,base`) | free DNS + Registrar | 10% CTR haircut; 24-char cap; exact beats shorter PMD |
| 7 | **Clickstream finalist check on available names only** (top `--clickstream-top`) | ~$0.09 each | real demand; bucket mismatch = SKIP |
| 8 | SERP top-10 for available only, 3 live samples (advanced) | $0.002 each | worst snapshot scored; unstable = WATCH |
| 9 | Authority: 3 bulk Backlinks calls for every organic root domain | ~$0.07 | 8+ giants = SKIP |
| 10 | Wayback CDX spam check | free | spam = SKIP |
| 11 | Core-noun/phrase check, SERP-overlap clustering, EV | free | BUILD/WATCH/PROBE/SKIP |

`--cheap-pass` stops after availability (stage 6). Availability is checked before clickstream: spending $0.09 on a domain that is already registered is the most common waste in an EMD hunt. The DNS NS prefilter uses Cloudflare DoH (free, parallel); RDAP confirms the survivors. Increase `--max-check` for a wider buy list. `--no-clickstream` is allowed only for a dry model run; an unchecked Google Ads bucket can never reach `BUILD`.

## Model (defaults, all overridable)

```
CTR   = 0.06 × (0.60 if AI Overview) × (0.70 if 3+ paid blocks)
             × (0.40 if answer_box)   × (0.30 if Google unit converter)
             × (0.85 if TLD != .com)

RPM   = 35   affiliate_b2b   CPC >= $8 AND buyer-intent token
      | 3    adsterra        everyone else (US banner/native band $2.50-3.50)

archetype revenue (overrides RPM; no graduation):
  document    $0.09/click   1% paid export x $9 (template, form, checklist, invoice)
  directory   $0.60/click   2% quote form x $30, capped at 30 leads/mo ($900)
  comparison  $0.75/click   1.5% affiliate x $50 (alternatives, vs, pricing)
  lookup      $0.30/click   1.5% part affiliate x $20 (error codes, compatibility)
  lead_gen    $1.1-2.7/click  8% call/form x $14-34 publisher payout (4% x $100 B2B), 150/mo floor
              local capture 35% of national volume (city pages, not the head term)
  display     RPM path      calculator/converter/generator/formatter/checker

lead_gen option value (stage 1 before stage 2):
  stage1 = domain price + $50 Bing test
  stage2 = remaining build cost, paid only when the smoke test passes
  EV     = (1 - p_fail) x (gross - opex - stage2) - stage1   (p_fail 0.45)
  volume = national clickstream x 0.35 --publisher payouts, not contractor ad costs

graduation: once month >= 4 AND clicks >= 5,000, latch to
            10 Home & Garden / 6 general (Journey by Mediavine tier)

ramp   = months 1-3 5% | 4-6 30% | 7-12 75% | 13-36 100%
lag    = 0 by default; `--lag-months N` models a delayed launch
EV     = (1 - 0.65) × (gross_36m - opex_36m) - setup_cost

owned hub (--owned-domain):
  no domain cost, p_fail 0.35, CTR ×1.3
  BUILD-OWNED when owned EV > EMD EV and >= --min-roi

exit    = --exit-multiple N adds N × final-month revenue (clean monetization only)

paid    = 3+ top ads: ×0.7 display | ×0.9 directory/comparison (buyers are bidding)
forum   = forum/UGC in top 3: +5 weak score
year    = 2019-2035 in the keyword: SKIP (never bake a year into a domain)
length  = slug > 24 chars: SKIP (truncated on mobile)
          lead_gen: up to 30 chars, then CTR x0.95 (long service phrases still rank)
SERP    = 3 live samples (--serp-samples); the WORST is scored
top3    = 2+ giants in positions 1-3: weak x0.7
unstable= weak range >= 20 or giant range >= 3 across samples: WATCH, re-run
PMD     = keyword + suffix (kit/hub/hq/desk/pro/base) when the exact .com is taken
          CTR x0.9; one domain per keyword, exact beats shorter PMD
```

Clicks are used as a sessions proxy: a single-purpose tool page is usually one session per organic click.

**Why graduation is modeled.** Adsterra cannot pay a contextual premium; its auction prices GEO, device, format and advertiser CPA. The premium-RPM upside arrives only after qualifying for a network with session/age floors:

| Network | Floor (as of late 2026) | Notes |
|---|---|---|
| Journey by Mediavine | 5,000 Tier-1 sessions/mo, domain ≥ 4 months, GA4 connected | contextual $10+ Home & Garden RPMs |
| Raptive | 25,000 monthly pageviews, US-heavy | lowered from 100k |
| Full Mediavine | $5,000/year ad revenue | replaced the old 50k-session bar |

Verify every threshold at application time; networks change terms.

**Graduation has a volume floor.** At 6% CTR, 5,000 clicks needs ~83,000 monthly searches (139,000 with an AI Overview). A 20–60k state EMD never graduates and stays on $3 Adsterra, which is why those rows model negative. Target tools with >100k volume if the graduation ramp is the thesis.

Archetype floors are lower where the monetization is per-action, not per-impression: directory accepts 300/mo, document/comparison/lookup 500/mo, display 300/mo plus the graduation-volume logic above. Detection is deterministic: a document artifact (`invoice`, `waiver`, `lease`, `nda`, `resume`, ...) or a document modifier (`template`, `checklist`, `tracker`, `spreadsheet`, `printable`) wins first; then `directory`/`contractors`/`near me`; then `alternatives`/`vs`/`pricing`; then `lookup`/`codes`/`errors`. Government/numbered forms (`i94 form`, `ds-11 form`) are free, not paid exports, so a bare `form` stays on the display/RPM path; only document artifacts (`invoice`, `waiver`, `lease`, `nda`, `resume`, ...) and `template`/`checklist`/`tracker`/`spreadsheet`/`printable` trigger the document model.

`--probe` never turns a bad domain into a BUILD: it only labels a gate-passing domain with negative model EV as a calibration experiment. `--lane b2b` swaps the display seeds for buyer-intent seeds; `--lane mixed` combines them; `--lane lead_gen` swaps in 150-2,500/mo local/B2B service seeds, forces the lead model, sums same-metro service variants (cap 3x the head term), treats Yelp/Angi/HomeAdvisor/Thumbtack/BBB/YellowPages as beatable soft aggregators, and gates on >= 12 Maps businesses per metro (depth 100, not the default 20). `data/lead_gen_seeds.txt` holds 68 ready-to-paste mid-tier-metro and commercial seeds.

Buyer-intent tokens: `employer business agency company commercial wholesale bulk contractor freelance invoice pricing cost quote hire roi profit ecommerce merchant seller freight logistics warehouse b2b store`. `tx paycheck calculator` therefore stays on Adsterra; `employer payroll cost calculator` can reach affiliate.

Lead-gen core noun is the first service token (`epoxy`, `septic`, `floor`, `repair`), not the city or the material adjective, so a title like "Epoxy Flooring" matches "garage floor epoxy installers". Soft aggregators (Yelp, Angi, HomeAdvisor, Thumbtack, BBB, YellowPages) are beatable in this lane, not giants; 3+ in the top 5 adds +15 weak score.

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

- `BUILD` — registrable standard domain, no spam history, beatable SERP, positive EV.
- `BUILD-OWNED` — `--owned-domain` set: the EMD is taken, premium or negative, but the same page on the owned hub clears the ROI floor with no domain purchase. The SERP gates still apply.
- `SKIP` — domain taken/unknown/premium/unsupported/over budget, Wayback spam hit, core noun missing from 2 of the top 3, 8+ giants, EV ≤ 0, ROI < 1× (`--min-roi`), or a year in the domain.
- `WATCH` — positive EV but no SERP evidence or weak score < 45.
- `PROBE` — only with `--probe`: passes domain/spam/synonym/giant/weak gates but EV < 0 or ROI < 1×. A deliberate $11 data-buying experiment; its value is measured CTR/RPM, not modeled profit.
- `BUILD` — registrable standard domain, no spam history, core noun confirmed, fewer than 8 giants, weak score ≥ 45, EV > 0.

Cluster rule: two keywords sharing **4+ top-10 publisher domains** are one opportunity. Cluster volume is the bucket maximum, never the sum; non-representative rows are marked `SKIP — same SERP cluster as …`.

## Hard rules

1. **One domain per validated build.** Multiple BUILD rows are variants of one opportunity until proven otherwise.
2. **Intent picks the monetization.** Display queries are Adsterra; the affiliate tier needs buyer intent, not just a high CPC.
3. **Registrar price is not optional.** Both `registration_cost` and `renewal_cost`; a premium domain at $2,500 kills the EV.
4. **Wayback or no BUILD.** A previously spammed domain inherits the penalty.
5. **`.com` first.** Non-commercial TLDs take a 15% CTR haircut.
6. **No synonym buckets.** Core noun missing from 2 of the top 3 = SKIP. Phrase missing from all top-10 titles = volume ×0.2.
7. **No YMYL defaults.** Seeds are trades, micro-ops and Home & Garden: weaker SERPs, no E-E-A-T wall, natural affiliate angles.
8. **No cross-linking between EMDs.** Google's scaled-content-abuse policy treats a templated multi-domain network as one site with hidden scale. No shared "our other calculators" footer; every domain isolated.
9. **Launch lean.** One excellent interactive tool + 5–10 genuinely distinct guides. Do not publish 50–200 programmatic sub-pages on a brand-new domain; the weakest link drags the whole site. Expand only after GSC shows real impressions and clicks, and pass the row-uniqueness test: strip the entity name from two siblings — if no unique formula, table or constant remains, merge them.
10. **Month-6 kill switch.** Below 500 monthly GSC impressions at month 6 with no upward slope → disable auto-renew in Cloudflare and move on. When one domain gains traction, spend the next 10 hours on *that* domain, not on domain #5.
11. **Computation above the fold.** Render a working tool (with a realistic SSR worked example) at the top of the viewport; never bury it under an intro. All interaction client-side, zero network round-trips.
12. **Monetize the artifact, not just the pageview.** Free unlimited calculations, then a $3–5 branded PDF estimate / material shopping list, plus dynamic material-quantity affiliate links. One 0.5% export conversion beats Adsterra on the same traffic.
13. **Install GA4 on day 1.** The 5,000-session/4-month graduation needs verified history; GA4 also feeds `calibrate.py`.
14. **Machine-readable for AI search.** `WebApplication` JSON-LD (`applicationCategory: UtilitiesApplication`, `offers.price: "0"`) and a pre-calculated HTML reference table below the tool.
15. **Protect CWV.** Vanilla JS for the tool, ad scripts deferred to idle/first interaction, every ad slot wrapped in a fixed `min-height` box. Adsterra layouts are a CLS risk.
16. **Tag core-update runs.** `--tag "dec-2026-core"` and annotate GSC; do not mistake update churn for a broken rule. Prefer long, specific guide questions over dictionary definitions.
17. **Owned hub first.** If an exact-match `.com` is taken (or premium) and the SERP is beatable, model the page on the owned hub with `--owned-domain`. No domain cost, lower failure rate and existing authority usually beat a fresh EMD. Three archetype sweeps found every available `.com` at scale already taken; the owned-hub comparison is the escape hatch.
18. **PMDs do not fix a SaaS wall.** A shorter `atsresumehq.com` is still competing with Jobscan, Enhancv and Resume.io; PMDs only solve inventory, not demand capture. Run the three-sample SERP first.
19. **Three revenue paths or no BUILD.** Each archetype carries a concrete path list (paid export + affiliate + email gate for documents; listings + leads + verified badge for directories). If only one path is plausible, the asset dies with one policy change.
20. **No year in the domain.** `2026payrollcalculator.com` is dead in 2027. Keep the root evergreen; update the year in `<title>`, `H1` and JSON-LD every January.
21. **Exit multiple only for clean monetization.** `--exit-multiple 30` is defensible for affiliate/SaaS/lead revenue; an Adsterra popunder site is nearly unsellable, so leave it at 0 for display.
22. **No fabricated precision.** EV is a range and a modeled number, not measured revenue. A single SERP snapshot moves the weak score ±10 and can add/remove an AI Overview; re-run before paying.

## Calibration (60–90 days)

```bash
python3 scripts/calibrate.py --csv actuals.csv
```

CSV columns: `domain,impressions,clicks,revenue_usd,months_since_launch,monetization`.
Writes `~/.seo_fleet/emd_hunter/calibration.json` with measured `base_ctr`, `p_fail` (share of mature domains under 10 clicks/mo) and per-tier RPM. The hunter loads it automatically; CLI flags still win.

## Roadmap (ordered by EV, not built)

1. **Aged-domain lane.** Scan registrar closeouts ($15–50) for Wayback-clean domains with 1+ year of age and a few natural referring domains. This is the only way to skip the 4-month trust/graduation delay without buying a premium.
2. **Trends velocity.** DataForSEO Trends API, `--min-growth 100`, so new regulations/formats are found before DR 80 publishers build pages.
3. **Bing/DDG arbitrage.** Bing SERP weakness + desktop B2B intent, for revenue months before Google lifts an EMD out of the sandbox.
4. **On-Page pre-launch audit.** One On-Page crawl for canonicals, duplicate titles, TTFB and accidental `noindex` before the first IndexNow ping.
5. **GSC striking-distance + indexation kill switch.** Weekly positions #6–#15 with impressions -> H2/guide; indexed/submitted < 70% at week 6 -> prune, do not scale.
6. **Affiliate link health.** Weekly outbound 200 check; a dead program landing page silently zeroes revenue.
7. **Review-mined gaps.** G2/Capterra/Shopify 1–2 star complaints, then `keywords_for_site` on the incumbents those reviews name.
8. **Expired-domain topical match.** Wayback history must match the new niche, not merely pass the casino-spam check.

Deliberately not built: a 50-domain portfolio dashboard, automated registrations, and any model that treats Google Ads volume as demand. The clickstream gate and owned-hub comparison are the two decisions that matter.

## Tests

```bash
python3 -m pytest tests -q
```

Covers CTR haircuts (including Google's unit converter), the single Adsterra tier, buyer intent, graduation latch, affiliate exemption, ramp, lag, risk-adjusted EV, renewal-cost opex, giant rejection, indie bonus, synonym detection, stale/bloated titles, beatable BUILD, SERP-overlap clustering, bucket volume, Wayback spam, RDAP fail-closed, Cloudflare registrability/tier/reason/price, the no-RDAP-after-definitive-answer rule, token preference, seasonality, programmatic flags, calibration, and the vendored DataForSEO client contract. All offline.
