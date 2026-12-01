#!/usr/bin/env python3
"""emd_hunter.py - find exact-match utility domains, rank by expected value, project revenue.

Pipeline (cheap -> expensive, every paid stage gated on the previous one):

  1. DataForSEO Labs keyword_ideas/live, ONE batched call for all seeds
     (--exact adds per-seed keyword_suggestions/live calls, ~$0.0125 each).
  2. Local filter (utility modifier, 2-3 words, volume/KD/CPC floors, brand denylist).
  3. Free RDAP availability check (rdap.org, no registrar key) for the top N only.
  4. SERP weakness (DataForSEO, paid) for AVAILABLE domains only.
  5. EV model: CTR from difficulty + measured SERP weakness, ad RPM from CPC,
     linear ranking ramp, 10% discount, execution-failure probability.

Reuses .agents/skills/improve-seo-with-data/scripts/dataforseo_client.py for
credentials, cost routing, and the SERP vulnerability score.

Usage:
    python3 scripts/emd_hunter.py --dry-run
    python3 scripts/emd_hunter.py --seeds "iban checker,pdf converter" --max-domains 10
    python3 scripts/emd_hunter.py --min-volume 1000 --max-kd 25 --top 5 --serp-mode queue
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dfs_client import DataForSEOClient, estimate_serp_cost, resolve_credentials

# --------------------------------------------------------------------- knobs

DEFAULT_SEEDS = [
    "mortgage calculator",
    "loan calculator",
    "vat calculator",
    "percentage calculator",
    "tip calculator",
    "salary calculator",
    "rent calculator",
    "currency converter",
    "unit converter",
    "pdf converter",
    "csv to json converter",
    "json formatter",
    "sql formatter",
    "timestamp converter",
    "base64 converter",
    "color converter",
    "cron expression generator",
    "qr code generator",
    "invoice generator",
    "password generator",
    "iban checker",
    "ssl checker",
    "dns checker",
    "spf checker",
    "cron checker",
    "wifi password checker",
    "word counter",
    "case converter",
]

UTILITY_MODIFIERS = (
    "calculator",
    "converter",
    "generator",
    "formatter",
    "checker",
    "validator",
    "encoder",
    "decoder",
    "timer",
    "counter",
)

# An EMD built on someone else's brand invites a UDRP and caps the exit.
BRAND_TOKENS = frozenset(
    {
        "adp",
        "amazon",
        "android",
        "apple",
        "airtable",
        "bluehost",
        "canva",
        "chatgpt",
        "ebay",
        "etsy",
        "excel",
        "facebook",
        "figma",
        "godaddy",
        "google",
        "gusto",
        "hubspot",
        "instagram",
        "iphone",
        "microsoft",
        "notion",
        "openai",
        "irs",
        "paychex",
        "paypal",
        "quickbooks",
        "redfin",
        "salesforce",
        "shopify",
        "stripe",
        "tiktok",
        "walmart",
        "windows",
        "woocommerce",
        "wordpress",
        "xero",
        "youtube",
        "zapier",
        "zillow",
    }
)

# Utility incumbents with deep backlink profiles: two of them in the top 3 means
# the SERP is defended, regardless of the composite vulnerability score.
INCUMBENT_TOOLS = frozenset(
    {
        "calculator.net",
        "omnicalculator.com",
        "rapidtables.com",
        "convertio.co",
        "smallpdf.com",
        "ilovepdf.com",
        "zamzar.com",
        "cloudconvert.com",
        "jsonformatter.org",
        "codebeautify.org",
        "freeformatter.com",
        "unitconverters.net",
        "calculatorsoup.com",
        "thecalculatorsite.com",
    }
)

# At-cost renewal estimates (Cloudflare/Porkbun, 2026). Verify at the registrar
# before buying; RDAP proves availability, not price.
TLD_PRICES_USD = {".com": 11.0, ".org": 12.0, ".io": 35.0, ".net": 12.0, ".co": 12.0}

# Pay/wage synonyms and US state names collapse to one cluster key, so
# "ny payroll calculator", "nys pay calculator" and "pay calculator ny" count
# as ONE opportunity (they need one domain and one tool, not three).
TOKEN_SYNONYMS = {
    "payroll": "pay",
    "pay": "pay",
    "paycheck": "pay",
    "wage": "pay",
    "wages": "pay",
    "salary": "pay",
    "salaries": "pay",
    "income": "pay",
    "calc": "calculator",
    "conv": "converter",
    "gen": "generator",
    "fmt": "formatter",
    "chk": "checker",
    "nys": "ny",
}

STATE_NAMES = {
    "alabama": "al",
    "alaska": "ak",
    "arizona": "az",
    "arkansas": "ar",
    "california": "ca",
    "colorado": "co",
    "connecticut": "ct",
    "delaware": "de",
    "florida": "fl",
    "georgia": "ga",
    "hawaii": "hi",
    "idaho": "id",
    "illinois": "il",
    "indiana": "in",
    "iowa": "ia",
    "kansas": "ks",
    "kentucky": "ky",
    "louisiana": "la",
    "maine": "me",
    "maryland": "md",
    "massachusetts": "ma",
    "michigan": "mi",
    "minnesota": "mn",
    "mississippi": "ms",
    "missouri": "mo",
    "montana": "mt",
    "nebraska": "ne",
    "nevada": "nv",
    "newhampshire": "nh",
    "newjersey": "nj",
    "newmexico": "nm",
    "newyork": "ny",
    "northcarolina": "nc",
    "northdakota": "nd",
    "ohio": "oh",
    "oklahoma": "ok",
    "oregon": "or",
    "pennsylvania": "pa",
    "rhodeisland": "ri",
    "southcarolina": "sc",
    "southdakota": "sd",
    "tennessee": "tn",
    "texas": "tx",
    "utah": "ut",
    "vermont": "vt",
    "virginia": "va",
    "washington": "wa",
    "westvirginia": "wv",
    "wisconsin": "wi",
    "wyoming": "wy",
}

TOOL_BRIEFS = {
    "calculator": "interactive calculator: inputs -> computed result, shareable via URL params",
    "converter": "converter: value or file in -> converted output instantly, no signup",
    "generator": "generator: form inputs -> copyable/downloadable output",
    "formatter": "formatter: paste input -> formatted output with copy button",
    "checker": "validator/checker: paste input -> pass/fail plus the exact failing reason",
    "validator": "validator: paste input -> pass/fail plus the exact failing reason",
    "encoder": "encoder: input -> encoded output, client-side only",
    "decoder": "decoder: input -> decoded output, client-side only",
    "timer": "timer: client-side countdown, no backend",
    "counter": "counter: paste input -> live count, client-side only",
}

# ------------------------------------------------------------- EV assumptions

CTR_TOP3 = 0.22  # blended CTR for positions 1-3
CTR_TAIL = 0.035  # blended CTR for positions 4-10
AIO_CTR_FACTOR = 0.75  # AI Overview present: utility queries keep most clicks
RPM_CPC_MULTIPLE = 12.0  # display RPM ~ CPC x 12 (1-2% ad CTR, $1 CPC -> ~$12 RPM)
RPM_FLOOR_USD = 1.5
RPM_CEIL_USD = 45.0
DISCOUNT_RATE = 0.10  # annual, compounded monthly
EXEC_FAILURE_PROB = 0.15  # never ships, never ranks, or gets filtered
BUILD_HOURS = 6.0
HOURLY_RATE_USD = 60.0


# ---------------------------------------------------------------- pure model


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def cluster_key(keyword: str) -> str:
    """One key per underlying opportunity (word order, pay synonyms, states)."""
    tokens = {STATE_NAMES.get(word, TOKEN_SYNONYMS.get(word, word)) for word in keyword.split()}
    return " ".join(sorted(tokens))


def slugify(keyword: str) -> str:
    return re.sub(r"[^a-z0-9]", "", keyword.lower())


def steady_state_ctr(kd: float, vuln_score: float, has_aio: bool) -> float:
    """Monthly CTR at steady state from difficulty and measured SERP weakness.

    Difficulty sets the prior probability of a top-3 slot; a beatable SERP
    (forums ranking, no exact-title match) nudges it up. Deliberately
    conservative: a new EMD is not assumed to outrank incumbents by default.
    """
    kd = clamp(kd, 0.0, 100.0)
    vuln = clamp(vuln_score, 0.0, 100.0)
    p_top3 = clamp(0.85 - 0.007 * kd + 0.003 * (vuln - 50.0), 0.05, 0.90)
    ctr = p_top3 * CTR_TOP3 + (1.0 - p_top3) * CTR_TAIL
    return ctr * AIO_CTR_FACTOR if has_aio else ctr


def ad_rpm(cpc: float, multiple: float = RPM_CPC_MULTIPLE) -> float:
    return clamp(cpc * multiple, RPM_FLOOR_USD, RPM_CEIL_USD)


def ramp_fraction(month: int, ramp_months: float) -> float:
    """Linear share of steady-state traffic in `month` (1-based)."""
    return clamp(month / max(ramp_months, 1.0), 0.0, 1.0)


def ramp_months_for(kd: float) -> float:
    return clamp(3.0 + kd / 10.0, 3.0, 12.0)


def project_months(
    volume: float,
    ctr: float,
    rpm: float,
    horizon: int,
    domain_annual_usd: float,
    maintenance_monthly_usd: float,
    setup_cost_usd: float,
    monthly_rate: float,
    ramp_months: float,
    affiliate_epc_usd: float,
    affiliate_ctr: float,
) -> list[dict[str, float]]:
    rows: list[dict[str, float]] = []
    cumulative = -setup_cost_usd
    for month in range(1, horizon + 1):
        clicks = volume * ctr * ramp_fraction(month, ramp_months)
        revenue = clicks * (rpm / 1000.0 + affiliate_ctr * affiliate_epc_usd)
        opex = domain_annual_usd / 12.0 + maintenance_monthly_usd
        net = revenue - opex
        cumulative += net
        discount = (1.0 + monthly_rate) ** month
        rows.append(
            {
                "month": float(month),
                "clicks": round(clicks, 1),
                "revenue_usd": round(revenue, 2),
                "opex_usd": round(opex, 2),
                "net_usd": round(net, 2),
                "cumulative_net_usd": round(cumulative, 2),
                "pv_revenue_usd": round(revenue / discount, 2),
                "pv_opex_usd": round(opex / discount, 2),
            }
        )
    return rows


def evaluate(
    *,
    volume: float,
    cpc: float,
    kd: float,
    vuln_score: float,
    has_aio: bool,
    domain_annual_usd: float,
    horizon: int = 36,
    setup_cost_usd: float = BUILD_HOURS * HOURLY_RATE_USD,
    maintenance_monthly_usd: float = 0.0,
    discount_rate: float = DISCOUNT_RATE,
    p_fail: float = EXEC_FAILURE_PROB,
    ctr_scale: float = 1.0,
    rpm_scale: float = 1.0,
    affiliate_epc_usd: float = 0.0,
    affiliate_ctr: float = 0.0,
) -> dict[str, Any]:
    """Expected NPV, ROI multiple, breakeven month and the projection table."""
    ctr = steady_state_ctr(kd, vuln_score, has_aio) * ctr_scale
    rpm = ad_rpm(cpc) * rpm_scale
    rows = project_months(
        volume=volume,
        ctr=ctr,
        rpm=rpm,
        horizon=horizon,
        domain_annual_usd=domain_annual_usd,
        maintenance_monthly_usd=maintenance_monthly_usd,
        setup_cost_usd=setup_cost_usd,
        monthly_rate=(1.0 + discount_rate) ** (1.0 / 12.0) - 1.0,
        ramp_months=ramp_months_for(kd),
        affiliate_epc_usd=affiliate_epc_usd,
        affiliate_ctr=affiliate_ctr,
    )
    pv_revenue = sum(r["pv_revenue_usd"] for r in rows)
    pv_opex = sum(r["pv_opex_usd"] for r in rows)
    pv_margin = pv_revenue - pv_opex
    ev = (1.0 - p_fail) * pv_margin - setup_cost_usd
    breakeven = next((int(r["month"]) for r in rows if r["cumulative_net_usd"] >= 0), None)
    return {
        "ctr": round(ctr, 4),
        "rpm_usd": round(rpm, 2),
        "steady_clicks": round(volume * ctr, 1),
        "steady_revenue_usd": round(volume * ctr * rpm / 1000.0, 2),
        "pv_revenue_usd": round(pv_revenue, 2),
        "pv_opex_usd": round(pv_opex, 2),
        "npv_if_success_usd": round(pv_margin - setup_cost_usd, 2),
        "ev_usd": round(ev, 2),
        "roi_multiple": round(ev / setup_cost_usd, 2) if setup_cost_usd > 0 else 0.0,
        "breakeven_month": breakeven,
        "cumulative_net_usd": rows[-1]["cumulative_net_usd"] if rows else 0.0,
        "projection": rows,
    }


def qualifies(
    keyword: str,
    *,
    volume: float,
    kd: float | None,
    cpc: float,
    min_volume: float,
    max_kd: float,
    min_cpc: float,
) -> tuple[bool, str]:
    words = keyword.split()
    if not 2 <= len(words) <= 3:
        return False, "not 2-3 words"
    if not any(word in UTILITY_MODIFIERS for word in words):
        return False, "no utility modifier"
    if any(word in BRAND_TOKENS for word in words):
        return False, "brand/trademark token"
    if len(slugify(keyword)) > 22:
        return False, "slug too long for an EMD"
    if kd is None:
        return False, "no difficulty data"
    if volume < min_volume:
        return False, f"volume {volume:.0f} < {min_volume:.0f}"
    if kd > max_kd:
        return False, f"kd {kd:.0f} > {max_kd:.0f}"
    if cpc < min_cpc:
        return False, f"cpc {cpc:.2f} < {min_cpc:.2f}"
    return True, ""


def tool_brief(keyword: str) -> str:
    for word in keyword.split():
        if word in TOOL_BRIEFS:
            return TOOL_BRIEFS[word]
    return "single-purpose utility tool"


# -------------------------------------------------------------- availability

Opener = Callable[..., Any]


def rdap_status(domain: str, *, opener: Opener = urllib.request.urlopen, timeout: float = 12.0) -> str:
    """available | taken | unknown, via rdap.org (free, no registrar key)."""
    request = urllib.request.Request(
        f"https://rdap.org/domain/{domain}",
        headers={"Accept": "application/rdap+json", "User-Agent": "saas-factory-emd-hunter/1.0"},
    )
    for attempt in (0, 1):
        try:
            with opener(request, timeout=timeout) as response:
                response.read(1)
                return "taken"
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return "available"
            if exc.code in (429, 500, 502, 503) and attempt == 0:
                time.sleep(2.0)
                continue
            return "unknown"
        except OSError:
            if attempt == 0:
                time.sleep(1.0)
                continue
            return "unknown"
    return "unknown"


def find_available_domain(
    slug: str,
    tlds: list[str],
    *,
    opener: Opener = urllib.request.urlopen,
    pause: float = 0.4,
) -> tuple[str, str, str]:
    """Returns (domain, status, tld). Stops at the first available TLD."""
    statuses: list[str] = []
    for tld in tlds:
        domain = f"{slug}{tld}"
        status = rdap_status(domain, opener=opener)
        statuses.append(status)
        time.sleep(pause)
        if status == "available":
            return domain, status, tld
    # Fail closed: a rate-limited/5xx RDAP answer proves nothing about ownership.
    return f"{slug}{tlds[0]}", ("unknown" if "unknown" in statuses else "taken"), tlds[0]


# ------------------------------------------------------------------ candidate


@dataclass
class Candidate:
    keyword: str
    volume: float
    kd: float
    cpc: float
    slug: str = ""
    domain: str = ""
    tld: str = ""
    domain_status: str = "unchecked"
    domain_price_usd: float = 0.0
    vuln_score: float = 50.0
    has_aio: bool = False
    serp_evidence: bool = False
    incumbent_hits: int = 0
    top_domains: str = ""
    ev_usd: float = 0.0
    ev_low_usd: float = 0.0
    ev_high_usd: float = 0.0
    roi_multiple: float = 0.0
    ev_per_build_hour: float = 0.0
    breakeven_month: int | None = None
    steady_revenue_usd: float = 0.0
    net_12m_usd: float = 0.0
    net_24m_usd: float = 0.0
    net_36m_usd: float = 0.0
    decision: str = "SKIP"
    reason: str = ""
    cluster: str = ""
    tool_type: str = ""


def score_candidate(candidate: Candidate, args: argparse.Namespace) -> Candidate:
    setup_cost = args.build_hours * args.hourly_rate + candidate.domain_price_usd
    base = evaluate(
        volume=candidate.volume,
        cpc=candidate.cpc,
        kd=candidate.kd,
        vuln_score=candidate.vuln_score,
        has_aio=candidate.has_aio,
        domain_annual_usd=candidate.domain_price_usd,
        horizon=args.horizon,
        setup_cost_usd=setup_cost,
        maintenance_monthly_usd=args.maintenance_monthly,
        discount_rate=args.discount_rate,
        p_fail=args.p_fail,
    )
    low = evaluate(
        volume=candidate.volume,
        cpc=candidate.cpc,
        kd=candidate.kd,
        vuln_score=candidate.vuln_score,
        has_aio=candidate.has_aio,
        domain_annual_usd=candidate.domain_price_usd,
        horizon=args.horizon,
        setup_cost_usd=setup_cost,
        maintenance_monthly_usd=args.maintenance_monthly,
        discount_rate=args.discount_rate,
        p_fail=args.p_fail,
        ctr_scale=0.6,
        rpm_scale=0.6,
    )
    high = evaluate(
        volume=candidate.volume,
        cpc=candidate.cpc,
        kd=candidate.kd,
        vuln_score=candidate.vuln_score,
        has_aio=candidate.has_aio,
        domain_annual_usd=candidate.domain_price_usd,
        horizon=args.horizon,
        setup_cost_usd=setup_cost,
        maintenance_monthly_usd=args.maintenance_monthly,
        discount_rate=args.discount_rate,
        p_fail=args.p_fail,
        ctr_scale=1.3,
        rpm_scale=1.4,
    )
    projection = base["projection"]
    candidate.ev_usd = base["ev_usd"]
    candidate.ev_low_usd = low["ev_usd"]
    candidate.ev_high_usd = high["ev_usd"]
    candidate.roi_multiple = base["roi_multiple"]
    candidate.ev_per_build_hour = round(base["ev_usd"] / args.build_hours, 2) if args.build_hours else 0.0
    candidate.breakeven_month = base["breakeven_month"]
    candidate.steady_revenue_usd = base["steady_revenue_usd"]
    candidate.net_12m_usd = next((r["cumulative_net_usd"] for r in projection if r["month"] == 12), 0.0)
    candidate.net_24m_usd = next((r["cumulative_net_usd"] for r in projection if r["month"] == 24), 0.0)
    candidate.net_36m_usd = projection[-1]["cumulative_net_usd"] if projection else 0.0
    candidate.tool_type = tool_brief(candidate.keyword)

    if candidate.domain_status != "available":
        candidate.decision = "SKIP"
        candidate.reason = f"domain {candidate.domain_status}"
    elif candidate.ev_usd <= 0:
        candidate.decision = "SKIP"
        candidate.reason = "negative EV at base assumptions"
    elif not candidate.serp_evidence:
        candidate.decision = "WATCH"
        candidate.reason = "no SERP evidence (rerun with --serp-mode live)"
    elif candidate.vuln_score < 40:
        candidate.decision = "WATCH"
        candidate.reason = f"title-optimized SERP (vulnerability {candidate.vuln_score:.0f}/100)"
    elif candidate.incumbent_hits >= 2:
        candidate.decision = "WATCH"
        candidate.reason = "incumbent utility tools hold the top 3"
    else:
        candidate.decision = "BUILD"
        candidate.reason = "available EMD, beatable SERP, positive EV"
    return candidate


# ---------------------------------------------------------------------- main


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Hunt exact-match utility domains and rank them by expected value.")
    parser.add_argument(
        "--seeds", default="", help="Comma-separated seed keywords (default: built-in utility seed set)."
    )
    parser.add_argument("--limit", type=int, default=500, help="Max Labs rows to pull.")
    parser.add_argument("--exact", action="store_true", help="Also run per-seed keyword_suggestions (bills per seed).")
    parser.add_argument("--min-volume", type=float, default=300.0)
    parser.add_argument("--max-kd", type=float, default=35.0)
    parser.add_argument("--min-cpc", type=float, default=0.2)
    parser.add_argument("--tlds", default=".com,.org,.io")
    parser.add_argument("--max-domains", type=int, default=25, help="Cap RDAP + SERP checks.")
    parser.add_argument("--serp-mode", choices=("live", "queue", "off"), default="live")
    parser.add_argument("--serp-wait", type=int, default=300, help="Seconds to wait in queue mode.")
    parser.add_argument("--horizon", type=int, default=36, help="Months to project.")
    parser.add_argument("--build-hours", type=float, default=BUILD_HOURS)
    parser.add_argument("--hourly-rate", type=float, default=HOURLY_RATE_USD)
    parser.add_argument("--maintenance-monthly", type=float, default=0.0)
    parser.add_argument("--discount-rate", type=float, default=DISCOUNT_RATE)
    parser.add_argument("--p-fail", type=float, default=EXEC_FAILURE_PROB)
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--out", default="~/.seo_fleet/emd_hunter")
    parser.add_argument("--dry-run", action="store_true", help="Print the plan and cost estimate, touch nothing.")
    return parser.parse_args(argv)


def seeds_from(args: argparse.Namespace) -> list[str]:
    if args.seeds.strip():
        return [seed.strip() for seed in args.seeds.split(",") if seed.strip()]
    return list(DEFAULT_SEEDS)


def fetch_candidates(
    client: DataForSEOClient, seeds: list[str], args: argparse.Namespace
) -> tuple[list[Candidate], list[str]]:
    # keyword_ideas batches up to 200 seeds in one request; keyword_suggestions
    # is exact-match and bills one request per seed, so it is opt-in.
    # include_serp_info=False: full per-keyword SERP payloads make the Labs call
    # slow and expensive; stage 4 fetches SERP only for available finalists.
    rows = client.keyword_ideas(seeds, limit=args.limit, min_volume=args.min_volume, include_serp_info=False)
    if args.exact:
        rows += client.keyword_suggestions(seeds, limit=args.limit, min_volume=args.min_volume, include_serp_info=False)
    candidates: dict[str, Candidate] = {}
    rejected: list[str] = []
    for row in rows:
        keyword = str(row.get("keyword") or "").strip().lower()
        if not keyword or keyword in candidates:
            continue
        volume = float(row.get("volume") or 0)
        raw_kd = row.get("difficulty")
        kd = float(raw_kd) if raw_kd is not None else None
        cpc = float(row.get("cpc") or 0)
        ok, reason = qualifies(
            keyword,
            volume=volume,
            kd=kd,
            cpc=cpc,
            min_volume=args.min_volume,
            max_kd=args.max_kd,
            min_cpc=args.min_cpc,
        )
        if not ok:
            rejected.append(f"{keyword}: {reason}")
            continue
        candidates[keyword] = Candidate(keyword=keyword, volume=volume, kd=kd, cpc=cpc, slug=slugify(keyword))
    ranked = sorted(candidates.values(), key=lambda c: c.volume * c.cpc / (c.kd + 1.0), reverse=True)
    return ranked, rejected


def verify_exact_volumes(
    client: DataForSEOClient, candidates: list[Candidate], args: argparse.Namespace
) -> list[Candidate]:
    """Replace Labs cluster volumes with exact-phrase Google Ads volumes.

    Labs suggestions report the *cluster* volume, so "pdf pdf converter" claims
    the same 246k as "pdf converter". Only the exact phrase can rank for an EMD;
    unresolved or below-floor phrases are dropped instead of trusted.
    """
    if not candidates:
        return []
    volumes = client.keyword_search_volume_live([c.keyword for c in candidates])
    verified: list[Candidate] = []
    for candidate in candidates:
        volume = volumes.get(candidate.keyword)
        if volume is None or volume < args.min_volume:
            continue
        candidate.volume = float(volume)
        verified.append(candidate)
    return verified


def check_domains(candidates: list[Candidate], args: argparse.Namespace) -> None:
    tlds = [tld if tld.startswith(".") else f".{tld}" for tld in args.tlds.split(",") if tld.strip()]
    for candidate in candidates:
        domain, status, tld = find_available_domain(candidate.slug, tlds)
        candidate.domain, candidate.domain_status, candidate.tld = domain, status, tld
        candidate.domain_price_usd = TLD_PRICES_USD.get(tld, 15.0)


def attach_serp(client: DataForSEOClient, candidates: list[Candidate], args: argparse.Namespace) -> None:
    available = [c for c in candidates if c.domain_status == "available"]
    if not available or args.serp_mode == "off":
        return
    keywords = [c.keyword for c in available]
    if args.serp_mode == "queue":
        response = client.post_serp_tasks(keywords, depth=10, tag="emd-hunter")
        task_ids = {str(task.get("id", "")) for task in response.get("tasks") or []}
        deadline = time.time() + args.serp_wait
        fetched: list[dict[str, Any]] = []
        seen: set[str] = set()
        while time.time() < deadline:
            for entry in client.collect_ready_tasks(allowed_task_ids=task_ids, expected_tag="emd-hunter"):
                keyword = str(entry.get("keyword") or "")
                if keyword and keyword not in seen:
                    seen.add(keyword)
                    fetched.append(entry)
            if len(seen) >= len(keywords):
                break
            time.sleep(15)
        scored = DataForSEOClient.score_fetched_results(fetched)
    else:
        fetched = []
        for keyword in keywords:
            fetched.extend(client.fetch_serp_live(keyword, depth=10))
        scored = DataForSEOClient.score_fetched_results(fetched)

    by_keyword = {row["keyword"]: row for row in scored}
    for candidate in available:
        row = by_keyword.get(candidate.keyword)
        if not row:
            continue
        candidate.serp_evidence = True
        candidate.vuln_score = float(row["vulnerability"]["score"])
        candidate.has_aio = bool(row["features"]["ai_overview"])
        top3 = [str(item.get("domain") or "") for item in row["top_10"][:3]]
        candidate.incumbent_hits = sum(1 for domain in top3 if domain in INCUMBENT_TOOLS)
        candidate.top_domains = ", ".join(
            str(item.get("domain") or "") for item in row["top_10"][:3] if item.get("domain")
        )


def print_plan(seeds: list[str], args: argparse.Namespace) -> None:
    print(f"Seeds: {len(seeds)} -> 1 batched Labs keyword_ideas call (~$0.07 at limit 500)")
    if args.exact:
        print(f"  + {min(len(seeds), 10)} keyword_suggestions calls (~$0.0125 each)")
    print("Exact-phrase volume: 1 Keywords Data batch (~$0.075 per 1,000 keywords)")
    print(f"RDAP availability checks: <= {args.max_domains} domains (free, rate-limited)")
    if args.serp_mode == "off":
        print("SERP weakness: OFF (ranking on volume/KD/CPC only, confidence LOW)")
    else:
        cost = estimate_serp_cost(args.max_domains, "live" if args.serp_mode == "live" else "queue")
        print(f"SERP weakness: <= {args.max_domains} available-domain SERPs, {args.serp_mode} mode (~${cost:.3f})")
    print(
        f"Projection: {args.horizon} months, {args.build_hours:.0f}h build at ${args.hourly_rate:.0f}/h, "
        f"{args.discount_rate:.0%} discount, p(fail)={args.p_fail:.0%}"
    )


def print_table(candidates: list[Candidate], top: int) -> None:
    header = (
        f"{'#':>2} {'keyword':<28} {'domain':<26} {'vol':>6} {'kd':>3} {'cpc':>5} {'vuln':>4} "
        f"{'EV$':>8} {'EV/hr':>7} {'ROI':>5} {'BE':>3} {'decision':<6}"
    )
    print(header)
    print("-" * len(header))
    for index, c in enumerate(candidates[:top], start=1):
        breakeven = f"{c.breakeven_month}" if c.breakeven_month else "-"
        print(
            f"{index:>2} {c.keyword[:28]:<28} {c.domain[:26]:<26} {c.volume:>6.0f} {c.kd:>3.0f} "
            f"{c.cpc:>5.2f} {c.vuln_score:>4.0f} {c.ev_usd:>8.0f} {c.ev_per_build_hour:>7.0f} "
            f"{c.roi_multiple:>5.1f} {breakeven:>3} {c.decision:<6}"
        )


def print_projection(candidate: Candidate, args: argparse.Namespace) -> None:
    base = evaluate(
        volume=candidate.volume,
        cpc=candidate.cpc,
        kd=candidate.kd,
        vuln_score=candidate.vuln_score,
        has_aio=candidate.has_aio,
        domain_annual_usd=candidate.domain_price_usd,
        horizon=args.horizon,
        setup_cost_usd=args.build_hours * args.hourly_rate + candidate.domain_price_usd,
        maintenance_monthly_usd=args.maintenance_monthly,
        discount_rate=args.discount_rate,
        p_fail=args.p_fail,
    )
    marks = {1, 3, 6, 9, 12, 18, 24, 30, 36}
    print(
        f"\nRevenue projection: {candidate.keyword} -> {candidate.domain} "
        f"(EV ${candidate.ev_low_usd:.0f} / ${candidate.ev_usd:.0f} / ${candidate.ev_high_usd:.0f})"
    )
    print(f"{'month':>5} {'clicks':>8} {'rev$':>9} {'net$':>9} {'cum$':>10}")
    for row in base["projection"]:
        if int(row["month"]) in marks or int(row["month"]) == args.horizon:
            print(
                f"{int(row['month']):>5} {row['clicks']:>8.0f} {row['revenue_usd']:>9.2f} "
                f"{row['net_usd']:>9.2f} {row['cumulative_net_usd']:>10.2f}"
            )
    print(
        f"Steady state: {base['steady_clicks']:.0f} clicks/mo, ${base['steady_revenue_usd']:.0f}/mo, "
        f"breakeven month {base['breakeven_month']}"
    )


def write_outputs(candidates: list[Candidate], args: argparse.Namespace) -> tuple[Path, Path]:
    out_dir = Path(os.path.expanduser(args.out))
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y-%m-%d")
    csv_path = out_dir / f"emd_shortlist_{stamp}.csv"
    json_path = out_dir / f"emd_shortlist_{stamp}.json"
    fields = list(asdict(candidates[0]).keys()) if candidates else []
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for candidate in candidates:
            writer.writerow(asdict(candidate))
    json_path.write_text(
        json.dumps(
            {"generated_at": datetime.now(UTC).isoformat(), "candidates": [asdict(c) for c in candidates]}, indent=2
        ),
        encoding="utf-8",
    )
    return csv_path, json_path


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    seeds = seeds_from(args)
    if args.dry_run:
        print_plan(seeds, args)
        return 0

    login, password = resolve_credentials()
    client = DataForSEOClient(login, password)
    candidates, rejected = fetch_candidates(client, seeds, args)
    print(f"Labs: {len(candidates)} qualifying utility keywords ({len(rejected)} rejected)", flush=True)
    if not candidates:
        print("No qualifying keywords. Widen --min-volume / --max-kd / --min-cpc or add seeds.")
        return 1

    candidates = verify_exact_volumes(client, candidates, args)
    print(f"Exact volume: {len(candidates)} phrases confirmed >= {args.min_volume:.0f}/mo", flush=True)
    if not candidates:
        print("No phrase has verified exact-match demand. Widen --min-volume or add seeds.")
        return 1
    candidates = candidates[: args.max_domains]
    check_domains(candidates, args)
    available = [c for c in candidates if c.domain_status == "available"]
    print(f"RDAP: {len(available)} available EMDs of {len(candidates)} checked", flush=True)

    if available:
        print(f"SERP: scoring {len(available)} available EMDs ({args.serp_mode})", flush=True)
    attach_serp(client, candidates, args)
    candidates = [score_candidate(c, args) for c in candidates]
    candidates.sort(key=lambda c: c.ev_usd, reverse=True)

    # Word-order and state variants of one query are one opportunity, not six.
    # Only the highest-EV member of a cluster stays eligible to build.
    first_in_cluster: dict[str, str] = {}
    for candidate in candidates:
        cluster = cluster_key(candidate.keyword)
        candidate.cluster = cluster
        if cluster in first_in_cluster:
            candidate.decision = "SKIP"
            candidate.reason = f"same opportunity as {first_in_cluster[cluster]}"
        else:
            first_in_cluster[cluster] = candidate.keyword
    print(f"Clusters: {len(candidates)} phrases -> {len(first_in_cluster)} distinct opportunities", flush=True)

    print_table(candidates, args.top)
    buildable = [c for c in candidates if c.decision == "BUILD"]
    if buildable:
        print_projection(buildable[0], args)
    else:
        print("\nNo BUILD-grade candidate. Do not buy a domain on this run.")
    csv_path, json_path = write_outputs(candidates, args)
    print(f"\nWrote {csv_path}\nWrote {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
