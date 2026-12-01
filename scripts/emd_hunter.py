#!/usr/bin/env python3
"""emd_hunter.py - domain-level EV for exact-match utility domains (v1.1).

What changed from v1.0: page-level "KD 0" is gone. Difficulty now comes from the
root-domain authority of the actual top-10, CTR is a realistic 6% baseline with
SERP crowding haircuts, RPM is tiered by monetization model, failure probability
is 65%, and one 36-month ramp replaces the fantasy #1-ranking curve.

Pipeline (cheap -> expensive):
  1. Labs keyword_ideas, one batched call.
  2. Local filter: 2-3 words, utility modifier, no brand token.
  3. Exact-phrase volume (Google Ads batch) - Labs reports cluster volume.
  4. Registrar price (Porkbun if keys exist, else RDAP + estimate), premium reject.
  5. SERP top-10 for available domains only.
  6. Root-domain authority for every organic result (3 bulk Backlinks calls).
  7. Wayback CDX spam check per candidate domain (free).
  8. SERP-overlap clustering (4+ shared URLs), EV, verdict.

Usage:
    python3 scripts/emd_hunter.py --dry-run
    python3 scripts/emd_hunter.py --max-serp 10
    python3 scripts/emd_hunter.py --cheap-pass --max-domains 25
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
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dfs_client import (
    DataForSEOClient,
    estimate_serp_cost,
    item_domain,
    load_env_credentials_file,
    resolve_credentials,
    tokenize,
)

# --------------------------------------------------------------------- seeds

DEFAULT_SEEDS = [
    "concrete yardage calculator",
    "roof pitch calculator",
    "rafter length calculator",
    "hvac btu calculator",
    "wire gauge calculator",
    "voltage drop calculator",
    "board foot calculator",
    "deck stair calculator",
    "paint coverage calculator",
    "tile calculator",
    "flooring calculator",
    "sod calculator",
    "drywall calculator",
    "carpet calculator",
    "paver calculator",
    "wallpaper calculator",
    "mulch calculator",
    "gravel calculator",
    "pallet stacking calculator",
    "dim weight calculator",
    "shipping weight calculator",
    "print bleed calculator",
    "dpi calculator",
    "cloud egress calculator",
    "utilization calculator",
    "aquarium stocking calculator",
    "aquarium dosing calculator",
    "pond volume calculator",
    "tank volume calculator",
    "resin calculator",
    "filament calculator",
    "espresso ratio calculator",
    "co2 calculator",
]

ARCHETYPE_SEEDS = [
    "invoice template",
    "bill of sale form",
    "lease agreement template",
    "contractors directory",
    "doulas directory",
    "senior caregivers directory",
    "adu builders directory",
    "crm alternatives",
    "accounting software pricing",
    "hvac error codes",
    "freight class lookup",
    "shed plans template",
    "lien waiver form",
    "lease addendum template",
    "change order template",
    "nda template",
    "rental lease agreement template",
    "water damage restoration contractors",
    "stump removal calculator",
]

B2B_SEEDS = [
    "contractor payroll calculator",
    "agency rate calculator",
    "ecommerce profit calculator",
    "saas pricing calculator",
    "freight class calculator",
    "payroll cost calculator",
    "warehouse space calculator",
    "invoice factoring calculator",
    "merchant fee calculator",
    "logistics cost calculator",
    "store profit calculator",
    "wholesale margin calculator",
    "hire cost calculator",
    "profit margin calculator",
    "roi calculator",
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

BRAND_TOKENS = frozenset(
    {
        "adp",
        "amazon",
        "avery",
        "enhancv",
        "indeed",
        "jobscan",
        "kickresume",
        "resumegenius",
        "resumeworded",
        "rezi",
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
        "irs",
        "microsoft",
        "notion",
        "openai",
        "paychex",
        "paypal",
        "quickbooks",
        "redfin",
        "desmos",
        "ti84",
        "casio",
        "wolfram",
        "symbolab",
        "mathway",
        "photomath",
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

FORUM_DOMAINS = frozenset(
    {
        "reddit.com",
        "quora.com",
        "stackexchange.com",
        "stackoverflow.com",
        "medium.com",
        "facebook.com",
        "youtube.com",
        "pinterest.com",
        "linkedin.com",
        "twitter.com",
        "x.com",
        "tiktok.com",
    }
)

SPAM_TOKENS = frozenset(
    {
        "casino",
        "slot",
        "togel",
        "sbobet",
        "gacor",
        "judi",
        "poker",
        "betting",
        "viagra",
        "cialis",
        "porn",
        "escort",
        "replica",
        "payday",
        "pharmacy",
        "seo services",
        "backlink",
        "crypto pump",
        "cheap loans",
    }
)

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
STATE_CODES = set(STATE_NAMES.values()) | {"nyc", "usa"}
STOPWORDS = frozenset({"and", "for", "the", "of", "to", "in", "with", "or", "a", "an", "my", "your"})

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

# ---------------------------------------------------- realistic EV constants

BASE_CTR = 0.06  # blended rank 3-6, not #1
AIO_CTR_FACTOR = 0.60  # AI Overview present
PAID_HEAVY_FACTOR = 0.70  # 3+ paid blocks above organic
ANSWER_BOX_FACTOR = 0.40  # Google answers it inline (native calculator)
NON_COM_CTR_FACTOR = 0.85  # .org/.io commercial mismatch
P_FAIL = 0.65  # most new EMDs never crack page 1
RAMP_STEPS = ((1, 3, 0.05), (4, 6, 0.30), (7, 12, 0.75), (13, 36, 1.00))
DISTRIBUTION_PLAYBOOK = (
    "IndexNow ping on deploy (Bing/DDG index in days)",
    "embed iframe with attribution backlink",
    "encode inputs in the URL + copy-link result",
    "editorial layer (formula, worked examples, 5-10 guides) for ranking, not ad review",
)

RPM_TIERS = {"affiliate_b2b": 35.0, "adsterra": 3.0}
# Adsterra prices by GEO/device/format, not page topic. Contextual Home & Garden
# RPMs only exist after graduating to a premium network (Journey by Mediavine).
GRADUATION_RPM = {"home_garden": 10.0, "general": 6.0}
BUILD_DECISIONS = ("BUILD", "BUILD-OWNED", "PROBE")
ARCHETYPE_MODIFIERS = {
    "document": {"template", "checklist", "tracker", "spreadsheet", "printable"},
    "directory": {"directory", "vendors", "contractors", "specialists"},
    "comparison": {"alternatives", "vs", "pricing", "comparison", "tools"},
    "lookup": {"lookup", "codes", "errors", "compatibility", "specs"},
}
DOCUMENT_ARTIFACTS = {
    "invoice",
    "bill",
    "waiver",
    "contract",
    "resume",
    "letter",
    "nda",
    "lease",
    "receipt",
    "estimate",
    "quote",
    "sow",
    "agreement",
    "proposal",
}
ARCHETYPE_REVENUE = {
    "display": {"rpc": 0.0, "cap": 0.0},
    "document": {"rpc": 0.09, "cap": 0.0},  # 1% paid export x $9
    "directory": {"rpc": 0.60, "cap": 900.0},  # 2% quote form x $30, 30 leads/mo cap
    "comparison": {"rpc": 0.75, "cap": 0.0},  # 1.5% affiliate x $50
    "lookup": {"rpc": 0.30, "cap": 0.0},  # 1.5% part affiliate x $20
}
ARCHETYPE_MIN_VOLUME = {
    "display": 300,
    "document": 500,
    "directory": 300,
    "comparison": 500,
    "lookup": 500,
    "lead_gen": 150,
}
ARCHETYPE_PATHS = {
    "display": "Adsterra display; premium network after 5k clicks; sponsor slot",
    "lead_gen": "pay-per-call now; direct flat-fee lead rental after 5-10 calls/mo; featured listing",
    "document": "paid PDF export; affiliate software; email-gated spreadsheet",
    "directory": "featured listings; pay-per-lead; verified provider badge",
    "comparison": "recurring SaaS affiliate; lead-gen; sponsored ranking",
    "lookup": "replacement-part affiliate; technician leads; paid API",
}
ARCHETYPE_MAX_WORDS = {"display": 3, "document": 4, "directory": 4, "comparison": 3, "lookup": 3, "lead_gen": 6}
LEAD_GEN_LANE = "lead_gen"
LEAD_GEN_MIN_VOLUME = 150
LEAD_GEN_MAX_SLUG = 30
LEAD_GEN_DEFAULT_VALUE = 14.0  # publisher-side payout, not contractor ad cost
LEAD_GEN_DEFAULT_CONV = 0.08
LEAD_GEN_B2B_CONV = 0.04
LEAD_GEN_B2B_VALUE = 100.0
LEAD_GEN_VALUES = (
    (("water", "damage"), 34.0),
    (("crawl", "space"), 30.0),
    (("foundation",), 30.0),
    (("roofing",), 30.0),
    (("window",), 20.0),
    (("septic",), 14.0),
    (("epoxy",), 30.0),
    (("plumbing",), 14.0),
    (("tree",), 20.0),
    (("dumpster",), 14.0),
    (("electrical",), 14.0),
)
LEAD_GEN_B2B_TOKENS = frozenset(
    {
        "commercial",
        "industrial",
        "freight",
        "backflow",
        "asbestos",
        "hood",
        "grease",
        "snow",
        "osha",
        "dot",
        "factoring",
    }
)
LEAD_GEN_SERVICE_TOKENS = frozenset(
    {
        "restoration",
        "roofing",
        "plumbing",
        "septic",
        "foundation",
        "epoxy",
        "tree",
        "dumpster",
        "window",
        "crawl",
        "insulation",
        "hvac",
        "electrical",
        "cleaning",
        "testing",
        "removal",
        "rental",
        "hire",
        "leasing",
        "repair",
        "installation",
        "coating",
        "abatement",
        "training",
        "factoring",
        "snow",
        "grease",
        "hood",
        "backflow",
        "asbestos",
        "concrete",
        "pumping",
        "encapsulation",
        "grinding",
        "vacuum",
        "inspection",
        "maintenance",
        "replacement",
        "treatment",
        "floor",
        "flooring",
    }
)
LEAD_GEN_BLOCK = frozenset({"template", "templates", "free", "download", "pdf", "form", "forms", "checklist"})
LEAD_GEN_METROS = frozenset(
    {
        "boise",
        "chattanooga",
        "sarasota",
        "spokane",
        "lubbock",
        "knoxville",
        "huntsville",
        "des",
        "moines",
        "peoria",
        "tulsa",
        "meridian",
        "nampa",
        "eagle",
        "caldwell",
    }
)
SOFT_AGGREGATORS = frozenset(
    {
        "yelp.com",
        "angi.com",
        "homeadvisor.com",
        "thumbtack.com",
        "bbb.org",
        "yellowpages.com",
        "mapquest.com",
        "nextdoor.com",
    }
)
LEAD_GEN_SEEDS = [
    "septic pumping boise",
    "water damage restoration boise",
    "foundation repair boise",
    "epoxy garage floor boise",
    "septic pumping chattanooga",
    "water damage restoration chattanooga",
    "roofing repair chattanooga",
    "crawl space encapsulation chattanooga",
    "septic pumping lubbock",
    "foundation repair lubbock",
    "tree removal lubbock",
    "dumpster rental lubbock",
    "commercial hood cleaning",
    "backflow testing",
    "grease trap cleaning",
    "freight factoring",
    "asbestos testing",
    "industrial floor coating",
    "commercial snow removal",
    "osha 30 training",
    "scissor lift rental",
    "boom lift rental",
    "roll off dumpster rental",
    "portable restroom rental",
    "luxury restroom trailer rental",
    "skid steer rental",
    "concrete saw rental",
    "cold storage trailer rental",
    "generator rental",
    "tent rental",
]
GRADUATION_SESSIONS = 5000
GRADUATION_MIN_MONTH = 4
HOME_GARDEN_TOKENS = frozenset(
    {
        "floor",
        "flooring",
        "tile",
        "paint",
        "sod",
        "mulch",
        "drywall",
        "carpet",
        "fence",
        "deck",
        "gravel",
        "topsoil",
        "paver",
        "wallpaper",
        "insulation",
        "roof",
        "roofing",
        "garden",
        "landscape",
        "lawn",
        "lumber",
        "plywood",
        "seed",
        "fertilizer",
        "irrigation",
        "countertop",
        "backsplash",
        "sqft",
    }
)

MAX_SLUG_LEN = 26
BUYER_INTENT_TOKENS = frozenset(
    {
        "employer",
        "business",
        "agency",
        "company",
        "commercial",
        "wholesale",
        "bulk",
        "contractor",
        "freelance",
        "invoice",
        "pricing",
        "cost",
        "quote",
        "hire",
        "roi",
        "profit",
        "ecommerce",
        "merchant",
        "seller",
        "freight",
        "logistics",
        "warehouse",
        "b2b",
        "store",
    }
)
GIANT_DR = 60.0  # DR >= 60 counts as a giant
GIANT_RD = 5000.0
BEATABLE_DR = 30.0
BEATABLE_RD = 100.0
MIN_WEAK_SCORE = 45
CLUSTER_OVERLAP = 4

TLD_PRICES_USD = {".com": 11.0, ".org": 12.0, ".io": 35.0, ".net": 12.0, ".co": 12.0}

TWO_PART_SUFFIXES = frozenset({"co.uk", "com.au", "co.nz", "com.br", "co.in", "org.uk", "co.za"})


# ------------------------------------------------------------------ helpers


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def slugify(keyword: str) -> str:
    return re.sub(r"[^a-z0-9]", "", keyword.lower())


def root_domain(host: str) -> str:
    host = host.lower().removeprefix("www.").strip(".")
    parts = host.split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in TWO_PART_SUFFIXES:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def cluster_key(keyword: str) -> str:
    tokens = {STATE_NAMES.get(word, TOKEN_SYNONYMS.get(word, word)) for word in keyword.split()}
    return " ".join(sorted(tokens))


def vertical_for(keyword: str) -> str:
    words = set(keyword.split())
    if "square footage" in keyword or words & HOME_GARDEN_TOKENS:
        return "home_garden"
    return "general"


def monetization_for(cpc: float, keyword: str = "") -> str:
    """Adsterra only. High CPC is not buyer intent: employees checking paychecks do not buy SaaS."""
    words = set(keyword.split())
    if cpc >= 8.0 and words & BUYER_INTENT_TOKENS:
        return "affiliate_b2b"
    return "adsterra"


def ctr_for(
    *,
    base_ctr: float,
    aio: bool,
    paid_count: int,
    answer_box: bool,
    tld: str,
    scale: float = 1.0,
    unit_converter: bool = False,
    paid_penalty: float = PAID_HEAVY_FACTOR,
) -> float:
    penalty = 1.0
    if aio:
        penalty *= AIO_CTR_FACTOR
    if paid_count >= 3:
        penalty *= paid_penalty
    if answer_box:
        penalty *= ANSWER_BOX_FACTOR
    if unit_converter:
        penalty *= 0.3
    if tld != ".com":
        penalty *= NON_COM_CTR_FACTOR
    return base_ctr * penalty * scale


def ramp_fraction(month: int) -> float:
    for low, high, share in RAMP_STEPS:
        if low <= month <= high:
            return share
    return 1.0 if month > 36 else 0.0


def project_months(
    *,
    volume: float,
    ctr: float,
    rpm: float,
    horizon: int,
    domain_annual_usd: float,
    setup_cost_usd: float,
    lag_months: int = 0,
    graduation_rpm: float = 0.0,
    graduation_sessions: int = GRADUATION_SESSIONS,
    graduation_min_month: int = GRADUATION_MIN_MONTH,
    revenue_per_click: float = 0.0,
    monthly_cap: float = 0.0,
) -> list[dict[str, float]]:
    opex = domain_annual_usd / 12.0
    cumulative = -setup_cost_usd
    graduated = False
    rows: list[dict[str, float]] = []
    for month in range(1, horizon + 1):
        active_month = month - lag_months
        share = ramp_fraction(active_month) if active_month > 0 else 0.0
        clicks = volume * ctr * share
        if graduation_rpm and not graduated and month >= graduation_min_month and clicks >= graduation_sessions:
            graduated = True
        month_rpm = graduation_rpm if graduated else rpm
        if revenue_per_click:
            revenue = clicks * revenue_per_click
            if monthly_cap:
                revenue = min(revenue, monthly_cap)
        else:
            revenue = clicks * month_rpm / 1000.0
        net = revenue - opex
        cumulative += net
        rows.append(
            {
                "month": float(month),
                "clicks": round(clicks, 1),
                "rpm_usd": round(month_rpm, 2),
                "revenue_usd": round(revenue, 2),
                "opex_usd": round(opex, 2),
                "net_usd": round(net, 2),
                "cumulative_net_usd": round(cumulative, 2),
            }
        )
    return rows


def evaluate(
    *,
    volume: float,
    cpc: float,
    aio: bool,
    paid_count: int,
    answer_box: bool,
    tld: str,
    domain_annual_usd: float,
    setup_cost_usd: float,
    base_ctr: float,
    p_fail: float,
    rpm_tiers: dict[str, float],
    horizon: int = 36,
    ctr_scale: float = 1.0,
    rpm_scale: float = 1.0,
    keyword: str = "",
    tier: str | None = None,
    lag_months: int = 0,
    unit_converter: bool = False,
    graduation_rpm: float = 0.0,
    graduation_sessions: int = GRADUATION_SESSIONS,
    graduation_min_month: int = GRADUATION_MIN_MONTH,
    revenue_per_click: float = 0.0,
    monthly_cap: float = 0.0,
    paid_penalty: float = PAID_HEAVY_FACTOR,
    exit_multiple: float = 0.0,
) -> dict[str, Any]:
    tier = tier or monetization_for(cpc, keyword)
    rpm = rpm_tiers.get(tier, 0.0) * rpm_scale
    revenue_per_click = revenue_per_click * rpm_scale
    ctr = ctr_for(
        base_ctr=base_ctr,
        aio=aio,
        paid_count=paid_count,
        answer_box=answer_box,
        tld=tld,
        scale=ctr_scale,
        unit_converter=unit_converter,
        paid_penalty=paid_penalty,
    )
    rows = project_months(
        volume=volume,
        ctr=ctr,
        rpm=rpm,
        horizon=horizon,
        domain_annual_usd=domain_annual_usd,
        setup_cost_usd=setup_cost_usd,
        lag_months=lag_months,
        graduation_rpm=graduation_rpm * rpm_scale,
        graduation_sessions=graduation_sessions,
        graduation_min_month=graduation_min_month,
        revenue_per_click=revenue_per_click,
        monthly_cap=monthly_cap,
    )
    graduated_month = next((int(row["month"]) for row in rows if row["rpm_usd"] > rpm), None)
    gross = sum(row["revenue_usd"] for row in rows)
    opex = sum(row["opex_usd"] for row in rows)
    exit_value = rows[-1]["revenue_usd"] * exit_multiple if exit_multiple else 0.0
    ev = (1.0 - p_fail) * (gross - opex + exit_value) - setup_cost_usd
    breakeven = next((int(row["month"]) for row in rows if row["cumulative_net_usd"] >= 0), None)
    first_month_revenue = volume * ctr * (revenue_per_click or rpm / 1000.0)
    if monthly_cap:
        first_month_revenue = min(first_month_revenue, monthly_cap)
    return {
        "monetization": tier,
        "revenue_per_click": round(revenue_per_click, 4),
        "rpm_usd": round(rpm if not revenue_per_click else revenue_per_click * 1000.0, 2),
        "ctr": round(ctr, 4),
        "monthly_clicks": round(volume * ctr, 1),
        "monthly_revenue_usd": round(first_month_revenue, 2),
        "gross_36m_usd": round(gross, 2),
        "exit_value_usd": round(exit_value, 2),
        "ev_usd": round(ev, 2),
        "roi_multiple": round(ev / setup_cost_usd, 2) if setup_cost_usd > 0 else 0.0,
        "breakeven_month": breakeven,
        "graduated_month": graduated_month,
        "projection": rows,
    }


def archetype_for(keyword: str) -> str:
    words = set(keyword.split())
    if words & DOCUMENT_ARTIFACTS or words & ARCHETYPE_MODIFIERS["document"]:
        return "document"
    if "near me" in keyword or words & ARCHETYPE_MODIFIERS["directory"]:
        return "directory"
    if words & ARCHETYPE_MODIFIERS["comparison"]:
        return "comparison"
    if words & ARCHETYPE_MODIFIERS["lookup"]:
        return "lookup"
    return "display"


def qualifies(
    keyword: str, *, volume: float, cpc: float, min_volume: float, min_cpc: float, lane: str = ""
) -> tuple[bool, str]:
    words = keyword.split()
    if any(re.fullmatch(r"(?:19|20)\d{2}", word) for word in words):
        return False, "year in domain"
    if lane == LEAD_GEN_LANE:
        if not 2 <= len(words) <= 6:
            return False, "lead-gen query must be 2-6 words"
        if any(word in LEAD_GEN_BLOCK for word in words):
            return False, "template/freebie query, not a paid service"
        if any(word in STOPWORDS for word in words):
            return False, "stopword phrasing"
        if any(word in BRAND_TOKENS for word in words):
            return False, "brand/trademark token"
        if len(slugify(keyword)) > LEAD_GEN_MAX_SLUG:
            return False, f"slug longer than {LEAD_GEN_MAX_SLUG} chars"
        if not (set(words) & LEAD_GEN_SERVICE_TOKENS):
            return False, "no lead-gen service token"
        if volume < LEAD_GEN_MIN_VOLUME:
            return False, f"volume {volume:.0f} < {LEAD_GEN_MIN_VOLUME:.0f}"
        return True, ""
    archetype = archetype_for(keyword)
    if not 2 <= len(words) <= ARCHETYPE_MAX_WORDS[archetype]:
        return False, "not 2-3 words"
    modifiers = set(UTILITY_MODIFIERS) | set().union(*ARCHETYPE_MODIFIERS.values())
    if words[-1] not in modifiers and not keyword.endswith("near me"):
        return False, "utility modifier must be the last word"
    if sum(1 for word in words[:-1] if word in UTILITY_MODIFIERS) > 0:
        return False, "utility modifier may only appear once, at the end"
    if any(word in STOPWORDS for word in words):
        return False, "stopword phrasing"
    if any(word in BRAND_TOKENS for word in words):
        return False, "brand/trademark token"
    if len(slugify(keyword)) > MAX_SLUG_LEN:
        return False, f"slug longer than {MAX_SLUG_LEN} chars"
    floor = max(min_volume, ARCHETYPE_MIN_VOLUME[archetype])
    if volume < floor:
        return False, f"volume {volume:.0f} < {floor:.0f}"
    if archetype in ("document", "directory"):
        cpc_floor = 0.0
    else:
        cpc_floor = max(min_cpc, 0.5 if archetype == "comparison" else min_cpc)
    if cpc < cpc_floor:
        return False, f"cpc {cpc:.2f} < {cpc_floor:.2f}"
    return True, ""


def tool_brief(keyword: str) -> str:
    for word in keyword.split():
        if word in TOOL_BRIEFS:
            return TOOL_BRIEFS[word]
    return "single-purpose utility tool"


def _stem(word: str) -> str:
    if len(word) > 6 and word.endswith("ing"):
        stem = word[:-3]
        if len(stem) >= 4:
            return stem
    if len(word) > 4 and word.endswith(("ches", "shes", "xes", "zes", "ses", "oes")):
        return word[:-2]
    if word.endswith("s") and len(word) > 3:
        return word[:-1]
    return word


def coverage_terms(keyword: str, lane: str = "") -> set[str]:
    """The core noun the top-3 titles must contain (state-first queries exempt)."""
    words = keyword.split()
    if not words or words[0] in STATE_CODES:
        return set()
    if lane == LEAD_GEN_LANE:
        for word in words:
            if word in LEAD_GEN_SERVICE_TOKENS:
                return {_stem(word)}
    return {_stem(words[0].replace("-", "").replace("_", ""))}


def phrase_terms(keyword: str) -> set[str]:
    """Every non-modifier word, stemmed; used to detect bucket-only phrasings."""
    words = keyword.split()
    if not words or words[0] in STATE_CODES:
        return set()
    return {_stem(word.replace("-", "").replace("_", "")) for word in words if word not in UTILITY_MODIFIERS}


def title_signals(titles: list[str]) -> dict[str, int]:
    current_year = datetime.now(UTC).year
    stale = 0
    for title in titles:
        match = re.search(r"\b20\d{2}\b", title)
        if match and int(match.group(0)) <= current_year - 2:
            stale += 1
    bloated = sum(1 for title in titles if len(title) > 90 or title.count("|") >= 2)
    return {"stale_count": stale, "bloated_count": bloated}


def programmatic_potential(keyword: str) -> str:
    words = set(keyword.split())
    if words & STATE_CODES or words & set(STATE_NAMES):
        return "high: state pages"
    if re.search(r"\b20\d{2}\b", keyword):
        return "high: year pages"
    if len(words & {"hourly", "weekly", "monthly", "bonus", "overtime", "salary"}) >= 2:
        return "medium: pay variants"
    return "low"


def seasonality(monthly: list[dict[str, Any]]) -> dict[str, Any]:
    pairs = [
        (int(item.get("month") or 0), int(item.get("search_volume") or 0))
        for item in monthly
        if item.get("search_volume") is not None
    ]
    values = [value for _month, value in pairs]
    if len(values) < 6 or max(values) <= 0:
        return {"ratio": 1.0, "peak_month": None, "launch_month": None, "seasonal": False}
    average = sum(values) / len(values)
    peak_month = pairs[values.index(max(values))][0] or None
    ratio = round(max(values) / average, 2) if average else 1.0
    launch = ((peak_month - 3) % 12) + 1 if peak_month else None
    return {"ratio": ratio, "peak_month": peak_month, "launch_month": launch, "seasonal": ratio >= 2.5}


# ------------------------------------------------------------- availability


def rdap_status(domain: str, *, opener: Callable[..., Any] = urllib.request.urlopen, timeout: float = 12.0) -> str:
    request = urllib.request.Request(
        f"https://rdap.org/domain/{domain}",
        headers={"Accept": "application/rdap+json", "User-Agent": "saas-factory-emd-hunter/1.1"},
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


CloudflareTransport = Callable[[str, str, dict[str, str]], dict[str, Any]]


def _cloudflare_transport(url: str, body: str, headers: dict[str, str]) -> dict[str, Any]:
    request = urllib.request.Request(url, data=body.encode(), method="POST", headers=headers)
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode())
        return payload if isinstance(payload, dict) else {}


@dataclass
class CloudflareCheck:
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)
    ok: bool = False
    error: str = ""


def cloudflare_domain_check(domains: list[str], *, transport: CloudflareTransport | None = None) -> CloudflareCheck:
    """Cloudflare Registrar Check: registrability, tier, registration + renewal price.

    POST /accounts/{account_id}/registrar/domain-check, 20 domains per call.
    Registration is never called. A definitive `registrable: false` (including
    `reason: domain_premium`) is final; only an API/auth failure may fall back
    to RDAP.
    """
    creds = load_env_credentials_file()
    token = (
        os.environ.get("CLOUDFLARE_REGISTRAR_API_TOKEN")
        or os.environ.get("CLOUDFLARE_API_TOKEN")
        or creds.get("CLOUDFLARE_REGISTRAR_API_TOKEN", "")
        or creds.get("CLOUDFLARE_API_TOKEN", "")
    )
    account = (
        os.environ.get("CLOUDFLARE_REGISTRAR_ACCOUNT_ID")
        or os.environ.get("CLOUDFLARE_ACCOUNT_ID")
        or creds.get("CLOUDFLARE_REGISTRAR_ACCOUNT_ID", "")
        or creds.get("CLOUDFLARE_ACCOUNT_ID", "")
    )
    if not token or not account:
        return CloudflareCheck(error="no credentials")
    rows: dict[str, dict[str, Any]] = {}
    unique = [domain.lower() for domain in dict.fromkeys(domains) if domain]
    for chunk in [unique[i : i + 20] for i in range(0, len(unique), 20)]:
        try:
            data = (transport or _cloudflare_transport)(
                f"https://api.cloudflare.com/client/v4/accounts/{account}/registrar/domain-check",
                json.dumps({"domains": chunk}),
                {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            )
        except Exception as exc:
            return CloudflareCheck(error=str(exc))
        if not data.get("success"):
            return CloudflareCheck(error="api rejected")
        for row in (data.get("result") or {}).get("domains") or []:
            name = str(row.get("name") or "").lower()
            pricing = row.get("pricing") or {}
            reason = str(row.get("reason") or "")
            tier = str(row.get("tier") or "").lower()
            try:
                price = float(str(pricing.get("registration_cost") or 0).replace("$", ""))
                renewal = float(str(pricing.get("renewal_cost") or 0).replace("$", ""))
            except ValueError:
                price, renewal = 0.0, 0.0
            rows[name] = {
                "available": bool(row.get("registrable")),
                "premium": tier == "premium" or reason == "domain_premium",
                "price": price,
                "renewal": renewal or price,
                "reason": reason,
            }
    return CloudflareCheck(rows=rows, ok=True)


def generate_pmds(
    candidates: list[Candidate], suffixes: list[str], *, ctr_penalty: float = 0.9, limit: int = 20
) -> list[Candidate]:
    """Partial-match domains for keywords whose exact .com is taken.

    A 10k-50k keyword is not dead because the exact name was parked in 2012;
    ``keywordkit.com`` / ``keywordhq.com`` can still own the intent. PMDs take a
    CTR haircut (default 10%) and the same 24-char cap.
    """
    generated: list[Candidate] = []
    for candidate in candidates:
        if candidate.domain_status == "available":
            continue
        for suffix in suffixes:
            slug = f"{candidate.slug}{suffix}"
            generated.append(
                Candidate(
                    keyword=candidate.keyword,
                    volume=candidate.volume,
                    cpc=candidate.cpc,
                    slug=slug,
                    monthly_searches=list(candidate.monthly_searches),
                    domain_kind="pmd",
                    ctr_penalty=ctr_penalty,
                )
            )
    generated.sort(key=lambda item: item.volume * max(item.cpc, 0.3), reverse=True)
    return generated[:limit]


def dedupe_by_keyword(candidates: list[Candidate]) -> list[Candidate]:
    """One domain per keyword; exact match beats a PMD, shorter PMD beats longer."""
    best: dict[str, Candidate] = {}
    for candidate in candidates:
        current = best.get(candidate.keyword)
        if current is None:
            best[candidate.keyword] = candidate
            continue
        current_exact = current.domain_kind != "pmd"
        candidate_exact = candidate.domain_kind != "pmd"
        if (candidate_exact and not current_exact) or (
            candidate_exact == current_exact and len(candidate.slug) < len(current.slug)
        ):
            best[candidate.keyword] = candidate
    return list(best.values())


def find_domain(
    slug: str,
    tlds: list[str],
    *,
    max_price: float,
    cf_check: CloudflareCheck | None = None,
    opener: Callable[..., Any] = urllib.request.urlopen,
    pause: float = 0.4,
) -> dict[str, Any]:
    check = cf_check or cloudflare_domain_check([f"{slug}{tld}" for tld in tlds])
    statuses: list[str] = []
    for tld in tlds:
        domain = f"{slug}{tld}"
        checked = check.rows.get(domain) if check.ok else None
        if checked is not None:
            if checked["premium"]:
                statuses.append("premium")
                continue
            if not checked["available"]:
                statuses.append("unsupported" if checked["reason"] == "extension_not_supported_via_api" else "taken")
                continue
            if checked["price"] > max_price:
                statuses.append("over_budget")
                continue
            return {
                "domain": domain,
                "status": "available",
                "tld": tld,
                "price": checked["price"],
                "renewal": checked["renewal"],
                "reason": checked["reason"],
                "price_source": "cloudflare",
                "premium": False,
            }
        if check.ok:
            # The API answered and did not list this domain: do not second-guess
            # it with RDAP.
            statuses.append("unsupported")
            continue
        # RDAP is a fallback for auth/network failure only.
        status = rdap_status(domain, opener=opener)
        time.sleep(pause)
        if status == "available":
            price = TLD_PRICES_USD.get(tld, 15.0)
            if price > max_price:
                statuses.append("over_budget")
                continue
            return {
                "domain": domain,
                "status": "available",
                "tld": tld,
                "price": price,
                "renewal": price,
                "reason": "",
                "price_source": "estimate",
                "premium": False,
            }
        statuses.append(status)
    status = next(
        (value for value in ("premium", "unsupported", "unknown") if value in statuses),
        "taken",
    )
    return {
        "domain": f"{slug}{tlds[0]}",
        "status": status,
        "tld": tlds[0],
        "price": 0.0,
        "renewal": 0.0,
        "reason": "",
        "price_source": "none",
        "premium": status == "premium",
    }


def assign_domains(
    candidates: list[Candidate],
    tlds: list[str],
    *,
    max_price: float,
    opener: Callable[..., Any] = urllib.request.urlopen,
    transport: CloudflareTransport | None = None,
    pause: float = 0.4,
) -> list[dict[str, Any]]:
    wanted = [f"{candidate.slug}{tld}" for candidate in candidates for tld in tlds]
    check = cloudflare_domain_check(wanted, transport=transport)
    return [
        find_domain(candidate.slug, tlds, max_price=max_price, cf_check=check, opener=opener, pause=pause)
        for candidate in candidates
    ]


def dns_has_ns(domain: str, *, opener: Callable[..., Any] = urllib.request.urlopen, timeout: float = 8.0) -> bool:
    """True when a domain has NS records (registered). Free, fast prefilter.

    Cloudflare DoH JSON: Status 0 + NS answers means registered. On any error
    return False so RDAP still confirms; a false negative only costs one RDAP
    call, never a wrong purchase.
    """
    request = urllib.request.Request(
        f"https://cloudflare-dns.com/dns-query?name={domain}&type=NS",
        headers={"Accept": "application/dns-json", "User-Agent": "saas-factory-emd-hunter/3.0"},
    )
    try:
        with opener(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
    except Exception:
        return False
    return payload.get("Status") == 0 and bool(payload.get("Answer"))


def prefilter_unregistered(
    domains: list[str], *, workers: int = 10, opener: Callable[..., Any] = urllib.request.urlopen
) -> list[str]:
    """Return domains with no NS records, before any RDAP/Cloudflare call."""
    from concurrent.futures import ThreadPoolExecutor

    unique = list(dict.fromkeys(domain.lower() for domain in domains if domain))
    if not unique:
        return []

    def check(domain: str) -> tuple[str, bool]:
        return domain, dns_has_ns(domain, opener=opener)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(check, unique))
    return [domain for domain, registered in results if not registered]


def wayback_check(
    domain: str, *, opener: Callable[..., Any] = urllib.request.urlopen, timeout: float = 12.0
) -> dict[str, Any]:
    url = f"https://web.archive.org/cdx/search/cdx?url={domain}&output=json&limit=50&fl=original&collapse=urlkey"
    request = urllib.request.Request(url, headers={"User-Agent": "saas-factory-emd-hunter/1.1"})
    try:
        with opener(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
    except Exception:
        return {"captures": 0, "spam_hits": [], "status": "unknown"}
    try:
        rows = json.loads(raw) if raw.strip() else []
    except json.JSONDecodeError:
        return {"captures": 0, "spam_hits": [], "status": "unknown"}
    urls = [row[0].lower() for row in rows[1:] if row]
    hits = sorted({token for token in SPAM_TOKENS for value in urls if token in value})
    return {"captures": len(urls), "spam_hits": hits, "status": "ok"}


# ---------------------------------------------------------------- SERP maths


def analyze_serp(items: list[dict[str, Any]], keyword: str, lane: str = "") -> dict[str, Any]:
    organic = [item for item in items if str(item.get("type")) == "organic"][:10]
    tokens = tokenize(keyword)
    domains: list[str] = []
    urls: list[str] = []
    titles: list[str] = []
    for item in organic:
        # Keep the lists parallel: a Google redirect result without a resolved
        # publisher still occupies its SERP slot.
        domains.append(item_domain(item))
        url = str(item.get("url") or "").split("?")[0].rstrip("/").lower()
        if url:
            urls.append(url)
        titles.append(str(item.get("title") or ""))
    title_match = (
        sum(1 for title in titles if tokens and tokens.issubset(tokenize(title))) / len(titles) if titles else 0.0
    )
    unoptimized = [bool(tokens) and not tokens.issubset(tokenize(title)) for title in titles]
    core = coverage_terms(keyword, lane=lane)
    top3_tokens = [tokenize(title) for title in titles[:3]]
    # Two of the top three must name the core noun; a single incidental match
    # ("Between Times" for "times calculator") is a misspelling bucket.
    core_hits = sum(1 for tokens in top3_tokens if core and core.issubset(tokens))
    core_present = not core or core_hits >= 2
    phrase = phrase_terms(keyword)
    all_tokens = [tokenize(title) for title in titles]
    phrase_exact = not phrase or any(phrase.issubset(tokens) for tokens in all_tokens)
    return {
        "domains": domains,
        "urls": urls,
        "titles": titles,
        "title_match_rate": title_match,
        "unoptimized": unoptimized,
        "core_present": core_present,
        "phrase_exact": phrase_exact,
        **title_signals(titles),
        "forum_count": sum(1 for domain in domains if any(forum in domain for forum in FORUM_DOMAINS)),
        "forum_top3": any(any(forum in domain for forum in FORUM_DOMAINS) for domain in domains[:3]),
        "aio": any(str(item.get("type")) == "ai_overview" for item in items),
        "answer_box": any(str(item.get("type")) == "answer_box" for item in items),
        "unit_converter": any(str(item.get("type")) in ("unit_converter", "google_unit_converter") for item in items),
        "item_types": {
            kind: sum(1 for item in items if str(item.get("type")) == kind)
            for kind in dict.fromkeys(str(item.get("type")) for item in items)
        },
        "paid_count": sum(1 for item in items if str(item.get("type")) == "paid"),
        "organic_count": len(organic),
    }


def weak_serp_score(analysis: dict[str, Any], authority: dict[str, dict[str, float]], lane: str = "") -> dict[str, Any]:
    giant_count = 0
    beatable_count = 0
    top3_giants = 0
    soft_agg_count = 0
    for index, domain in enumerate(analysis["domains"]):
        if not domain:
            continue
        root = root_domain(domain)
        row = authority.get(root, {})
        dr = float(row.get("dr", 0.0))
        rd = float(row.get("rd", 0.0))
        if lane == LEAD_GEN_LANE and root in SOFT_AGGREGATORS:
            # A national directory on a local query is a gap for a dedicated
            # local site, not an unbeatable giant.
            soft_agg_count += 1
            beatable_count += 1
            continue
        if dr >= GIANT_DR or rd >= GIANT_RD:
            giant_count += 1
            if index < 3:
                top3_giants += 1
        is_forum = any(forum in root for forum in FORUM_DOMAINS)
        unoptimized = analysis["unoptimized"][index] if index < len(analysis["unoptimized"]) else False
        if is_forum or rd < BEATABLE_RD or dr < BEATABLE_DR or unoptimized:
            beatable_count += 1
    indie_count = 0
    for domain in analysis["domains"][:5]:
        if not domain:
            continue
        root = root_domain(domain)
        row = authority.get(root, {})
        dr = float(row.get("dr", 0.0))
        rd = float(row.get("rd", 0.0))
        if lane == LEAD_GEN_LANE and root in SOFT_AGGREGATORS:
            continue
        if 0 < dr < BEATABLE_DR and rd < 500 and not any(forum in root for forum in FORUM_DOMAINS):
            indie_count += 1
    organic = max(sum(1 for value in analysis["domains"] if value), 1)
    score = (
        50.0 * (beatable_count / organic)
        + 20.0 * (1.0 - analysis["title_match_rate"])
        + 10.0 * (1.0 if analysis["forum_count"] else 0.0)
        + 5.0 * (1.0 if analysis.get("forum_top3") else 0.0)
        + 10.0 * (0.0 if analysis["aio"] else 1.0)
        + 10.0 * (0.0 if analysis["answer_box"] else 1.0)
        - 10.0 * (1.0 if analysis.get("unit_converter") else 0.0)
        - 10.0 * (1.0 if analysis["paid_count"] >= 3 else 0.0)
        + (10.0 if indie_count else 0.0)
        + (5.0 if analysis.get("stale_count", 0) >= 2 else 0.0)
        + (5.0 if analysis.get("bloated_count", 0) >= 3 else 0.0)
    )
    if giant_count >= 6:
        score *= 0.4
    elif giant_count >= 4:
        score *= 0.7
    if top3_giants >= 2:
        # Positions 1-3 take most clicks; a giant there closes the SERP even
        # when positions 4-10 are weak.
        score *= 0.7
    if lane == LEAD_GEN_LANE and soft_agg_count >= 3:
        score += 15.0
    return {
        "weak_score": round(clamp(score, 0.0, 100.0), 1),
        "giant_count": giant_count,
        "top3_giants": top3_giants,
        "beatable_count": beatable_count,
        "indie_count": indie_count,
        "soft_agg_count": soft_agg_count,
    }


def dedupe_volume_buckets(candidates: list[Candidate], overlap: float = 0.6) -> list[Candidate]:
    """Google Ads returns one bucket for close variants; keep the cleanest phrasing."""

    def normalized(keyword: str) -> set[str]:
        return {word.rstrip("s") for word in keyword.split()}

    kept: list[Candidate] = []
    for candidate in sorted(candidates, key=lambda item: (len(item.keyword.split()), len(item.slug), -item.volume)):
        tokens = normalized(candidate.keyword)
        duplicate = False
        for existing in kept:
            if round(existing.volume) != round(candidate.volume):
                continue
            other = normalized(existing.keyword)
            union = tokens | other
            if union and len(tokens & other) / len(union) >= overlap:
                duplicate = True
                break
        if not duplicate:
            kept.append(candidate)
    return kept


def apply_clusters(candidates: list[Candidate], min_overlap: int = CLUSTER_OVERLAP) -> dict[int, str]:
    """Merges SERP-overlap groups; returns {id(duplicate): representative keyword}."""
    duplicates: dict[int, str] = {}
    for group in cluster_by_overlap(candidates, min_overlap):
        representative = max(group, key=lambda candidate: (candidate.volume, candidate.cpc))
        representative.cluster = cluster_key(representative.keyword)
        representative.cluster_size = len(group)
        representative.volume = max(candidate.volume for candidate in group)
        for member in group:
            member.cluster = representative.cluster
            member.cluster_size = len(group)
            if member is not representative:
                duplicates[id(member)] = representative.keyword
    return duplicates


def cluster_by_overlap(candidates: list[Candidate], min_overlap: int = CLUSTER_OVERLAP) -> list[list[Candidate]]:
    parent = list(range(len(candidates)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for i in range(len(candidates)):
        for j in range(i + 1, len(candidates)):
            # Google often returns redirect URLs (google.com/goto?...) that share
            # no path, so the stable identity is the publisher domain set.
            shared = len(set(candidates[i].top_domain_list) & set(candidates[j].top_domain_list))
            if shared >= min_overlap:
                parent[find(i)] = find(j)
    groups: dict[int, list[Candidate]] = {}
    for index, candidate in enumerate(candidates):
        groups.setdefault(find(index), []).append(candidate)
    return list(groups.values())


# ------------------------------------------------------------------ candidate


@dataclass
class Candidate:
    keyword: str
    volume: float
    cpc: float
    slug: str
    lane: str = "display"
    cluster_key: str = ""
    cluster_size: int = 0
    cluster_volume: float = 0.0
    lead_value_usd: float = 0.0
    lead_conversion: float = 0.0
    soft_aggregator_count: int = 0
    maps_businesses: int = 0
    maps_liquidity_ok: bool | None = None
    monthly_searches: list[dict[str, Any]] = field(default_factory=list)
    domain: str = ""
    tld: str = ""
    domain_status: str = "unchecked"
    domain_reason: str = ""
    domain_kind: str = "exact"
    ctr_penalty: float = 1.0
    google_volume: float = 0.0
    volume_source: str = ""
    domain_price_usd: float = 0.0
    domain_renewal_usd: float = 0.0
    price_source: str = ""
    premium: bool = False
    serp_evidence: bool = False
    serp_samples: list[dict[str, Any]] = field(default_factory=list)
    serp_sample_count: int = 0
    serp_unstable: bool = False
    serp_weak_range: float = 0.0
    serp_giant_range: int = 0
    top3_giants: int = 0
    top_urls: list[str] = field(default_factory=list)
    top_domain_list: list[str] = field(default_factory=list)
    top_titles: list[str] = field(default_factory=list)
    unoptimized_flags: list[bool] = field(default_factory=list)
    top_domains: str = ""
    weak_score: float = 0.0
    giant_count: int = 0
    beatable_count: int = 0
    title_match_rate: float = 0.0
    aio: bool = False
    answer_box: bool = False
    unit_converter: bool = False
    item_types: dict[str, int] = field(default_factory=dict)
    paid_count: int = 0
    forum_count: int = 0
    forum_top3: bool = False
    core_present: bool = True
    stale_count: int = 0
    bloated_count: int = 0
    indie_count: int = 0
    synonym_bucket: bool = False
    phrase_exact: bool = True
    effective_volume: float = 0.0
    core_noun: str = ""
    wayback_captures: int = 0
    wayback_spam: list[str] = field(default_factory=list)
    wayback_status: str = ""
    archetype: str = "display"
    monetization: str = ""
    vertical: str = "general"
    graduation_rpm: float = 0.0
    graduated_month: int | None = None
    rpm_usd: float = 0.0
    ctr: float = 0.0
    monthly_clicks: float = 0.0
    monthly_revenue_usd: float = 0.0
    gross_36m_usd: float = 0.0
    ev_usd: float = 0.0
    ev_low_usd: float = 0.0
    ev_high_usd: float = 0.0
    roi_multiple: float = 0.0
    ev_per_build_hour: float = 0.0
    owned_ev_usd: float = 0.0
    owned_ev_low_usd: float = 0.0
    owned_ev_high_usd: float = 0.0
    owned_roi_multiple: float = 0.0
    owned_monthly_clicks: float = 0.0
    owned_projection: list[dict[str, float]] = field(default_factory=list)
    owned_monthly_revenue_usd: float = 0.0
    owned_breakeven_month: int | None = None
    revenue_paths: str = ""
    breakeven_month: int | None = None
    projection: list[dict[str, float]] = field(default_factory=list)
    seasonality_ratio: float = 1.0
    peak_month: int | None = None
    launch_month: int | None = None
    seasonal: bool = False
    programmatic: str = "low"
    cluster: str = ""
    cluster_size: int = 1
    decision: str = "SKIP"
    reason: str = ""
    tool_type: str = ""


def lead_value_for(keyword: str) -> float:
    words = set(keyword.split())
    if words & LEAD_GEN_B2B_TOKENS:
        return LEAD_GEN_B2B_VALUE
    for tokens, value in LEAD_GEN_VALUES:
        if all(token in words for token in tokens):
            return value
    return LEAD_GEN_DEFAULT_VALUE


def collapse_lead_gen_clusters(candidates: list[Candidate], *, top: int = 5, cap_multiple: float = 3.0) -> None:
    """Sum same-metro service variants; never merge different metros."""
    groups: dict[str, list[Candidate]] = {}
    for candidate in candidates:
        words = candidate.keyword.split()
        metros = tuple(word for word in words if word in LEAD_GEN_METROS)
        if not metros:
            candidate.cluster_volume = candidate.volume
            continue
        service = " ".join(
            word
            for word in words
            if word not in LEAD_GEN_METROS
            and word not in {"cost", "near", "me", "best", "company", "companies", "service", "services", "local"}
        )
        key = f"{metros[0]}|{service}"
        candidate.cluster_key = key
        groups.setdefault(key, []).append(candidate)
    for key, group in groups.items():
        peak = max(item.volume for item in group)
        total = sum(sorted((item.volume for item in group), reverse=True)[:top])
        cluster = min(total, peak * cap_multiple)
        for item in group:
            item.cluster_key = key
            item.cluster_size = len(group)
            item.cluster_volume = float(cluster)


def score_candidate(
    candidate: Candidate, args: argparse.Namespace, *, base_ctr: float, p_fail: float, rpm_tiers: dict[str, float]
) -> Candidate:
    setup_cost = args.build_hours * args.hourly_rate + candidate.domain_price_usd
    if candidate.lane == LEAD_GEN_LANE and len(candidate.slug) > args.max_domain_length:
        # Long service phrases still rank; the only cost is a shorter mobile
        # display, so charge a 5% CTR haircut instead of rejecting the domain.
        candidate.ctr_penalty *= 0.95
    candidate.effective_volume = candidate.cluster_volume or (
        candidate.volume if candidate.phrase_exact else round(candidate.volume * 0.2, 1)
    )
    tier = monetization_for(candidate.cpc, candidate.keyword)
    candidate.archetype = LEAD_GEN_LANE if candidate.lane == LEAD_GEN_LANE else archetype_for(candidate.keyword)
    if candidate.lane == LEAD_GEN_LANE:
        lead_value = args.lead_value or lead_value_for(candidate.keyword)
        lead_conv = args.lead_conv or (
            LEAD_GEN_B2B_CONV if set(candidate.keyword.split()) & LEAD_GEN_B2B_TOKENS else LEAD_GEN_DEFAULT_CONV
        )
        candidate.lead_value_usd = lead_value
        candidate.lead_conversion = lead_conv
        model = {"rpc": lead_value * lead_conv, "cap": 0.0}
        base_ctr = args.lead_ctr
        p_fail = args.lead_p_fail
        # A national EMD cannot capture the whole head term: Google shows a
        # different local SERP per metro. Model only the share reachable via
        # city/cost-guide pages, not 100% of the national volume.
        national_volume = candidate.cluster_volume or candidate.volume
        candidate.effective_volume = round(national_volume * args.local_capture, 1)
        stage1 = candidate.domain_price_usd + args.stage1_test_budget
        stage2 = max(0.0, args.build_hours * args.hourly_rate - stage1)
        # Stage 2 is only paid when the $50 smoke test passes; the option is
        # worth more than charging the full build against every probe.
        setup_cost = stage1 + (1.0 - p_fail) * stage2
        tier = LEAD_GEN_LANE
    else:
        model = ARCHETYPE_REVENUE[candidate.archetype]
    revenue_per_click = model["rpc"] if candidate.archetype != "display" else 0.0
    monthly_cap = model["cap"] if candidate.archetype != "display" else 0.0
    candidate.vertical = vertical_for(candidate.keyword)
    graduation_rpm = 0.0
    if candidate.archetype == "display" and tier == "adsterra":
        graduation_rpm = args.graduation_rpm if args.graduation_rpm is not None else GRADUATION_RPM[candidate.vertical]
    lag = args.lag_months
    common = dict(
        volume=candidate.effective_volume or candidate.volume,
        cpc=candidate.cpc,
        aio=candidate.aio,
        paid_count=candidate.paid_count,
        answer_box=candidate.answer_box,
        tld=candidate.tld,
        domain_annual_usd=candidate.domain_renewal_usd or candidate.domain_price_usd,
        setup_cost_usd=setup_cost,
        base_ctr=base_ctr * candidate.ctr_penalty,
        p_fail=p_fail,
        rpm_tiers=rpm_tiers,
        horizon=args.horizon,
        keyword=candidate.keyword,
        tier=tier,
        lag_months=lag,
        unit_converter=candidate.unit_converter,
        graduation_rpm=graduation_rpm,
        graduation_sessions=args.graduation_sessions,
        graduation_min_month=args.graduation_month,
        revenue_per_click=revenue_per_click,
        monthly_cap=monthly_cap,
        paid_penalty=0.9 if candidate.archetype in ("directory", "comparison") else PAID_HEAVY_FACTOR,
        exit_multiple=args.exit_multiple,
    )
    base = evaluate(**common)
    low = evaluate(**common, ctr_scale=0.6, rpm_scale=0.6)
    high = evaluate(**common, ctr_scale=1.3, rpm_scale=1.4)
    if args.owned_domain:
        owned_common = dict(common)
        owned_common.update(
            domain_annual_usd=0.0,
            setup_cost_usd=args.build_hours * args.hourly_rate,
            p_fail=args.owned_p_fail,
        )
        owned = evaluate(**owned_common, ctr_scale=args.owned_ctr_mult)
        owned_low = evaluate(**owned_common, ctr_scale=args.owned_ctr_mult * 0.6, rpm_scale=0.6)
        owned_high = evaluate(**owned_common, ctr_scale=args.owned_ctr_mult * 1.3, rpm_scale=1.4)
        candidate.owned_ev_usd = owned["ev_usd"]
        candidate.owned_ev_low_usd = owned_low["ev_usd"]
        candidate.owned_ev_high_usd = owned_high["ev_usd"]
        candidate.owned_roi_multiple = owned["roi_multiple"]
        candidate.owned_projection = owned["projection"]
        candidate.owned_monthly_clicks = owned["monthly_clicks"]
        candidate.owned_monthly_revenue_usd = owned["monthly_revenue_usd"]
        candidate.owned_breakeven_month = owned["breakeven_month"]
    candidate.monetization = candidate.archetype if revenue_per_click else base["monetization"]
    candidate.revenue_paths = ARCHETYPE_PATHS[candidate.archetype]
    candidate.graduation_rpm = graduation_rpm
    candidate.graduated_month = base["graduated_month"]
    candidate.rpm_usd = base["rpm_usd"]
    candidate.ctr = base["ctr"]
    candidate.monthly_clicks = base["monthly_clicks"]
    candidate.monthly_revenue_usd = base["monthly_revenue_usd"]
    candidate.gross_36m_usd = base["gross_36m_usd"]
    candidate.ev_usd = base["ev_usd"]
    candidate.ev_low_usd = low["ev_usd"]
    candidate.ev_high_usd = high["ev_usd"]
    candidate.roi_multiple = base["roi_multiple"]
    candidate.ev_per_build_hour = round(base["ev_usd"] / args.build_hours, 2) if args.build_hours else 0.0
    candidate.breakeven_month = base["breakeven_month"]
    candidate.projection = base["projection"]
    candidate.tool_type = tool_brief(candidate.keyword)

    if candidate.domain_status != "available":
        candidate.decision, candidate.reason = "SKIP", f"domain {candidate.domain_status}"
    elif candidate.premium:
        candidate.decision, candidate.reason = "SKIP", "premium domain"
    elif len(candidate.slug) > (LEAD_GEN_MAX_SLUG if candidate.lane == LEAD_GEN_LANE else args.max_domain_length):
        limit = LEAD_GEN_MAX_SLUG if candidate.lane == LEAD_GEN_LANE else args.max_domain_length
        candidate.decision = "SKIP"
        candidate.reason = f"slug {len(candidate.slug)} chars > {limit}: truncated on mobile SERPs"
    elif candidate.maps_liquidity_ok is False:
        candidate.decision = "SKIP"
        candidate.reason = (
            f"thin local market: {candidate.maps_businesses} Maps businesses < {args.maps_min_businesses}"
        )
    elif candidate.wayback_spam:
        candidate.decision, candidate.reason = "SKIP", f"wayback spam: {', '.join(candidate.wayback_spam[:3])}"
    elif candidate.synonym_bucket:
        candidate.decision = "SKIP"
        candidate.reason = f"synonym bucket: top-3 titles miss '{candidate.core_noun}'"
    elif not candidate.serp_evidence:
        candidate.decision, candidate.reason = "WATCH", "no SERP evidence (rerun with --serp-mode live)"
    elif candidate.giant_count >= 8:
        candidate.decision, candidate.reason = "SKIP", f"{candidate.giant_count}/10 giants hold the SERP"
    elif candidate.serp_unstable:
        candidate.decision = "WATCH"
        candidate.reason = (
            f"SERP unstable across {candidate.serp_sample_count} samples: weak range "
            f"{candidate.serp_weak_range:.0f}, giant range {candidate.serp_giant_range}; re-run before buying"
        )
    elif candidate.weak_score < args.min_weak_score:
        candidate.decision = "WATCH"
        candidate.reason = f"weak score {candidate.weak_score:.0f} < {args.min_weak_score}"
    elif candidate.ev_usd <= 0:
        if args.probe:
            candidate.decision = "PROBE"
            candidate.reason = f"calibration probe: model EV ${candidate.ev_usd:.0f}, data value not modeled"
        else:
            candidate.decision, candidate.reason = "SKIP", "negative EV at 65% failure"
    elif candidate.roi_multiple < args.min_roi:
        if args.probe:
            candidate.decision = "PROBE"
            candidate.reason = f"calibration probe: ROI {candidate.roi_multiple:.1f}x below floor"
        else:
            candidate.decision = "SKIP"
            candidate.reason = f"ROI {candidate.roi_multiple:.1f}x < {args.min_roi:.1f}x floor"
    else:
        candidate.decision, candidate.reason = "BUILD", "beatable SERP, positive risk-adjusted EV"
    if (
        args.owned_domain
        and candidate.serp_evidence
        and not candidate.wayback_spam
        and not candidate.synonym_bucket
        and candidate.giant_count < 8
        and candidate.weak_score >= args.min_weak_score
        and candidate.owned_ev_usd > 0
        and candidate.owned_roi_multiple >= args.min_roi
        and candidate.owned_ev_usd > candidate.ev_usd
    ):
        candidate.decision = "BUILD-OWNED"
        candidate.reason = (
            f"owned hub {args.owned_domain}: EV ${candidate.owned_ev_usd:.0f} vs EMD ${candidate.ev_usd:.0f}"
        )
    if not candidate.phrase_exact and candidate.decision in ("BUILD", "WATCH", "PROBE"):
        candidate.reason += " (phrase not in any top-10 title: volume x0.2)"
    return candidate


def apply_clickstream(
    client: DataForSEOClient, candidates: list[Candidate], args: argparse.Namespace
) -> list[Candidate]:
    """Replace Google Ads buckets with clickstream volume for the finalists.

    A bucket like 201,000 can be 183 real searches. The finalist gate runs before
    Registrar/SERP spend; unchecked candidates never reach a BUILD.
    """
    if not args.clickstream_top:
        for candidate in candidates:
            candidate.volume_source = "google_ads"
        return candidates
    attempts = sorted(candidates, key=lambda item: item.volume * max(item.cpc, 0.3), reverse=True)[
        : max(args.clickstream_top, args.clickstream_checks)
    ]
    volumes = client.clickstream_volumes(
        [candidate.keyword for candidate in attempts],
        location_code=args.location_code,
        language_code=args.language_code,
    )
    kept: list[Candidate] = []
    for candidate in attempts:
        if candidate not in candidates:
            continue
        real = volumes.get(candidate.keyword)
        candidate.google_volume = candidate.volume
        if real is None:
            candidate.decision, candidate.reason = "SKIP", "no clickstream volume"
            continue
        candidate.volume = real
        candidate.volume_source = "clickstream"
        if real < args.min_volume:
            candidate.decision = "SKIP"
            candidate.reason = (
                f"clickstream {real:.0f} < {args.min_volume:.0f}/mo (Google Ads bucket {candidate.google_volume:.0f})"
            )
            continue
        if len(kept) < args.clickstream_top:
            kept.append(candidate)
    return kept


# ---------------------------------------------------------------------- fetch


def load_calibration(path: str) -> dict[str, Any]:
    candidates = [Path(path)] if path else [Path.home() / ".seo_fleet" / "emd_hunter" / "calibration.json"]
    for candidate in candidates:
        if candidate.is_file():
            try:
                payload = json.loads(candidate.read_text(encoding="utf-8"))
                return payload if isinstance(payload, dict) else {}
            except json.JSONDecodeError:
                return {}
    return {}


def fetch_rows(client: DataForSEOClient, seeds: list[str], args: argparse.Namespace) -> list[dict[str, Any]]:
    site_targets = [site.strip() for site in args.sites.split(",") if site.strip()]
    if site_targets:
        from concurrent.futures import ThreadPoolExecutor, as_completed

        rows: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = {
                pool.submit(
                    client.keywords_for_site,
                    site,
                    location_code=args.location_code,
                    language_name="english" if args.language_code == "en" else args.language_code,
                    limit=args.limit,
                    min_volume=args.min_volume,
                ): site
                for site in site_targets
            }
            for future in as_completed(futures):
                site = futures[future]
                batch = future.result()
                rows += batch
                print(f"  {site}: {len(batch)} rows", flush=True)
        return rows

    def ideas(seed_list: list[str]) -> list[dict[str, Any]]:
        return client.keyword_ideas(
            seed_list,
            location_code=args.location_code,
            language_name="english" if args.language_code == "en" else args.language_code,
            limit=args.limit,
            min_volume=LEAD_GEN_MIN_VOLUME if args.lane == LEAD_GEN_LANE else args.min_volume,
            include_serp_info=False,
        )

    if len(seeds) > 3:
        from concurrent.futures import ThreadPoolExecutor, as_completed

        rows = []
        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = {pool.submit(ideas, [seed]): seed for seed in seeds}
            for future in as_completed(futures):
                seed = futures[future]
                try:
                    batch = future.result()
                except Exception as exc:
                    print(f"  {seed}: FAILED ({exc})", flush=True)
                    continue
                rows += batch
                print(f"  {seed}: {len(batch)} rows", flush=True)
    else:
        rows = ideas(seeds)
    if args.exact:
        rows += client.keyword_suggestions(
            seeds,
            location_code=args.location_code,
            language_name="english" if args.language_code == "en" else args.language_code,
            limit=args.limit,
            min_volume=LEAD_GEN_MIN_VOLUME if args.lane == LEAD_GEN_LANE else args.min_volume,
            include_serp_info=False,
        )
    return rows


def build_candidates(rows: list[dict[str, Any]], args: argparse.Namespace) -> list[Candidate]:
    found: dict[str, Candidate] = {}
    for row in rows:
        keyword = str(row.get("keyword") or "").strip().lower()
        if not keyword or keyword in found:
            continue
        volume = float(row.get("volume") or 0)
        cpc = float(row.get("cpc") or 0)
        ok, _reason = qualifies(
            keyword, volume=volume, cpc=cpc, min_volume=args.min_volume, min_cpc=args.min_cpc, lane=args.lane
        )
        if not ok:
            continue
        found[keyword] = Candidate(
            keyword=keyword,
            volume=volume,
            cpc=cpc,
            slug=slugify(keyword),
            lane=args.lane if args.lane == LEAD_GEN_LANE else "display",
            monthly_searches=list(row.get("monthly_searches") or []),
        )
    return list(found.values())


def verify_exact_volumes(
    client: DataForSEOClient, candidates: list[Candidate], args: argparse.Namespace
) -> list[Candidate]:
    if not candidates:
        return []
    volumes = client.keyword_search_volume_live(
        [candidate.keyword for candidate in candidates],
        location_code=args.location_code,
        language_name="english" if args.language_code == "en" else args.language_code,
    )
    verified: list[Candidate] = []
    for candidate in candidates:
        volume = volumes.get(candidate.keyword)
        floor = LEAD_GEN_MIN_VOLUME if args.lane == LEAD_GEN_LANE else args.min_volume
        if volume is None or volume < floor:
            continue
        candidate.volume = float(volume)
        verified.append(candidate)
    return verified


def _apply_analysis(candidate: Candidate, analysis: dict[str, Any]) -> None:
    candidate.serp_evidence = True
    candidate.top_urls = analysis.get("urls") or []
    candidate.top_domain_list = analysis["domains"]
    candidate.top_titles = analysis["titles"]
    candidate.unoptimized_flags = analysis["unoptimized"]
    candidate.title_match_rate = round(analysis["title_match_rate"], 3)
    candidate.aio = analysis["aio"]
    candidate.answer_box = analysis["answer_box"]
    candidate.unit_converter = analysis["unit_converter"]
    candidate.item_types = dict(analysis.get("item_types") or {})
    candidate.paid_count = analysis["paid_count"]
    candidate.forum_count = analysis["forum_count"]
    candidate.forum_top3 = bool(analysis.get("forum_top3"))
    candidate.core_present = bool(analysis.get("core_present", True))
    candidate.synonym_bucket = not candidate.core_present
    candidate.phrase_exact = bool(analysis.get("phrase_exact", True))
    candidate.core_noun = ", ".join(sorted(coverage_terms(candidate.keyword, lane=candidate.lane)))
    candidate.stale_count = int(analysis["stale_count"])
    candidate.bloated_count = int(analysis["bloated_count"])
    candidate.top_domains = ", ".join(analysis["domains"][:3])


def attach_maps_liquidity(client: DataForSEOClient, candidates: list[Candidate], args: argparse.Namespace) -> None:
    """Count active local businesses; thin metros cannot pay for rented leads."""
    if args.lane != LEAD_GEN_LANE or args.maps_min_businesses <= 0:
        return
    for candidate in candidates:
        try:
            try:
                businesses = client.maps_local_pack(
                    candidate.keyword,
                    location_code=args.location_code,
                    language_code=args.language_code,
                    depth=args.maps_depth,
                )
            except RuntimeError:
                businesses = client.maps_local_pack(
                    candidate.keyword, location_code=args.location_code, language_code=args.language_code, depth=20
                )
        except RuntimeError as exc:
            print(f"  maps {candidate.keyword}: {exc}", flush=True)
            candidate.maps_liquidity_ok = None
            continue
        candidate.maps_businesses = len(businesses)
        candidate.maps_liquidity_ok = len(businesses) >= args.maps_min_businesses


def attach_serp(client: DataForSEOClient, candidates: list[Candidate], args: argparse.Namespace) -> None:
    if not candidates or args.serp_mode == "off":
        return
    keywords = [candidate.keyword for candidate in candidates]
    sample_count = max(1, args.serp_samples)
    results: dict[str, list[list[dict[str, Any]]]] = {}
    if args.serp_mode == "queue":
        response = client.post_serp_tasks(keywords, depth=10, tag="emd-hunter")
        task_ids = {str(task.get("id", "")) for task in response.get("tasks") or []}
        deadline = time.time() + args.serp_wait
        fetched: dict[str, list[dict[str, Any]]] = {}
        while time.time() < deadline:
            for entry in client.collect_ready_tasks(allowed_task_ids=task_ids, expected_tag="emd-hunter"):
                keyword = str(entry.get("keyword") or "")
                if keyword and keyword not in fetched:
                    fetched[keyword] = list(entry.get("items") or [])
            if len(fetched) >= len(keywords):
                break
            time.sleep(15)
        results = {keyword: [items] for keyword, items in fetched.items() if items}
    else:
        for keyword in keywords:
            samples: list[list[dict[str, Any]]] = []
            for _ in range(sample_count):
                entries = client.fetch_serp_live(
                    keyword,
                    location_code=args.location_code,
                    language_code=args.language_code,
                    depth=10,
                    advanced=True,
                )
                items: list[dict[str, Any]] = []
                for entry in entries:
                    items.extend(entry.get("items") or [])
                if items:
                    samples.append(items)
            if samples:
                results[keyword] = samples

    for candidate in candidates:
        batch = results.get(candidate.keyword) or []
        analyses = [analyze_serp(items, candidate.keyword, lane=candidate.lane) for items in batch if items]
        if not analyses:
            continue
        candidate.serp_samples = analyses
        candidate.serp_sample_count = len(analyses)
        _apply_analysis(candidate, analyses[0])


def attach_authority(client: DataForSEOClient, candidates: list[Candidate]) -> dict[str, dict[str, float]]:
    roots: set[str] = set()
    for candidate in candidates:
        samples = candidate.serp_samples or [{"domains": candidate.top_domain_list}]
        for analysis in samples:
            for domain in analysis.get("domains") or []:
                if domain:
                    roots.add(root_domain(domain))
    if not roots:
        return {}
    ranks = client.bulk_ranks(sorted(roots))
    referring = client.bulk_referring_domains(sorted(roots))
    spam = client.bulk_spam_score(sorted(roots))
    authority: dict[str, dict[str, float]] = {}
    for root in roots:
        authority[root] = {
            "dr": round(ranks.get(root, 0.0) / 10.0, 1),
            "rd": referring.get(root, 0.0),
            "spam": spam.get(root, 0.0),
        }
    return authority


def apply_authority(candidate: Candidate, authority: dict[str, dict[str, float]]) -> None:
    if not candidate.serp_evidence:
        return
    samples = candidate.serp_samples
    if not samples:
        samples = [
            {
                "domains": candidate.top_domain_list,
                "titles": candidate.top_titles,
                "unoptimized": candidate.unoptimized_flags,
                "title_match_rate": candidate.title_match_rate,
                "forum_count": candidate.forum_count,
                "forum_top3": candidate.forum_top3,
                "aio": candidate.aio,
                "answer_box": candidate.answer_box,
                "unit_converter": candidate.unit_converter,
                "paid_count": candidate.paid_count,
                "stale_count": candidate.stale_count,
                "bloated_count": candidate.bloated_count,
                "organic_count": max(len(candidate.top_urls), 1),
            }
        ]
    scored_samples = [(weak_serp_score(analysis, authority, lane=candidate.lane), analysis) for analysis in samples]
    worst, worst_analysis = min(scored_samples, key=lambda pair: pair[0]["weak_score"])
    _apply_analysis(candidate, worst_analysis)
    candidate.weak_score = worst["weak_score"]
    candidate.giant_count = worst["giant_count"]
    candidate.top3_giants = worst.get("top3_giants", 0)
    candidate.beatable_count = worst["beatable_count"]
    candidate.indie_count = int(worst["indie_count"])
    candidate.soft_aggregator_count = int(worst.get("soft_agg_count", 0))
    weak_values = [scored["weak_score"] for scored, _ in scored_samples]
    giant_values = [scored["giant_count"] for scored, _ in scored_samples]
    candidate.serp_weak_range = round(max(weak_values) - min(weak_values), 1)
    candidate.serp_giant_range = max(giant_values) - min(giant_values)
    candidate.serp_unstable = candidate.serp_weak_range >= 20 or candidate.serp_giant_range >= 3


def print_debug(candidates: list[Candidate], authority: dict[str, dict[str, float]]) -> None:
    """Raw top-10 evidence: why a SERP is (or is not) counted as giant-heavy."""
    for candidate in candidates:
        if not candidate.serp_evidence:
            continue
        print(
            f"\n[{candidate.keyword}] -> {candidate.domain} | weak {candidate.weak_score} "
            f"| giants {candidate.giant_count} | top3 {candidate.top3_giants} "
            f"| samples {candidate.serp_sample_count} (weak range {candidate.serp_weak_range:.0f}) "
            f"| indie {candidate.indie_count}"
        )
        print(
            f"  core='{candidate.core_noun}' present={candidate.core_present} "
            f"stale={candidate.stale_count} bloated={candidate.bloated_count} "
            f"types={candidate.item_types}"
        )
        for index, domain in enumerate(candidate.top_domain_list):
            row = authority.get(root_domain(domain), {})
            dr = float(row.get("dr", 0.0))
            rd = float(row.get("rd", 0.0))
            tag = (
                "GIANT" if dr >= GIANT_DR or rd >= GIANT_RD else ("indie" if 0 < dr < BEATABLE_DR and rd < 500 else "")
            )
            title = candidate.top_titles[index] if index < len(candidate.top_titles) else ""
            print(f"  {index + 1:>2}. {domain[:40]:<40} dr={dr:>5.1f} rd={rd:>8.0f} {tag:<5} {title[:64]}")


def print_plan(seeds: list[str], args: argparse.Namespace) -> None:
    if args.sites:
        sites = [site.strip() for site in args.sites.split(",") if site.strip()]
        print(f"Sites: {len(sites)} -> {len(sites)} keywords_for_site call(s) (~${len(sites) * 0.07:.2f})")
    else:
        labs_calls = len(seeds) if len(seeds) > 3 else 1
        print(f"Seeds: {len(seeds)} -> {labs_calls} Labs keyword_ideas call(s) (~${labs_calls * 0.07:.2f})")
    if args.archetypes:
        print(f"Archetype filter: {args.archetypes}")
    print("Exact-phrase volume: 1 Keywords Data batch (~$0.075 per 1,000 keywords)")
    cf_ready = bool(
        (os.environ.get("CLOUDFLARE_REGISTRAR_API_TOKEN") or os.environ.get("CLOUDFLARE_API_TOKEN"))
        and (os.environ.get("CLOUDFLARE_REGISTRAR_ACCOUNT_ID") or os.environ.get("CLOUDFLARE_ACCOUNT_ID"))
    )
    print(f"Registrar: {'Cloudflare Registrar check (free)' if cf_ready else 'RDAP (free) + price estimate'}")
    print(f"DNS prefilter: up to {args.max_check} names x TLDs, free (Cloudflare DoH)")
    if args.cheap_pass:
        print("Cheap pass: stop after availability/pricing (no SERP, no authority, no EV).")
    else:
        serp_mode = args.serp_mode if args.serp_mode != "off" else "live"
        cost = estimate_serp_cost(min(args.max_domains, args.max_serp), serp_mode)
        print(f"SERP: <= {min(args.max_domains, args.max_serp)} live SERPs (~${cost:.3f})")
        print("Authority: 3 bulk Backlinks calls (~$0.07) | Wayback: free")
        if args.clickstream_top:
            checks = max(args.clickstream_top, args.clickstream_checks)
            print(f"Clickstream finalist check: up to {checks} (~${checks * 0.09:.2f})")
    if args.lane == LEAD_GEN_LANE:
        print(
            f"Model: lead CTR {args.lead_ctr:.0%}, p_fail {args.lead_p_fail:.0%}, "
            f"lead value ${args.lead_value or LEAD_GEN_DEFAULT_VALUE:.0f} (per-trade default), "
            f"stage1 ${args.stage1_test_budget:.0f} test + domain, stage2 only on pass"
        )
        print(f"Maps liquidity: >= {args.maps_min_businesses} businesses per metro (~$0.002 each)")
    else:
        print(
            f"Model: base CTR {args.base_ctr or BASE_CTR:.0%}, p_fail {args.p_fail or P_FAIL:.0%}, "
            f"RPM tiers {RPM_TIERS}, graduation >= {args.graduation_sessions} clicks at month "
            f"{args.graduation_month}, lag {args.lag_months} months"
        )


def print_table(candidates: list[Candidate], top: int) -> None:
    header = (
        f"{'#':>2} {'keyword':<26} {'domain':<26} {'vol':>7} {'cpc':>6} {'tier':<15} "
        f"{'weak':>4} {'gi':>2} {'be':>2} {'ind':>3} {'EV$':>7} {'own$':>7} {'ROI':>5} {'BE':>3} {'dec':<11}"
    )
    print(header)
    print("-" * len(header))
    for index, candidate in enumerate(candidates[:top], start=1):
        breakeven = str(candidate.breakeven_month) if candidate.breakeven_month else "-"
        print(
            f"{index:>2} {candidate.keyword[:26]:<26} {candidate.domain[:26]:<26} {candidate.volume:>7.0f} "
            f"{candidate.cpc:>6.2f} {candidate.monetization:<15} {candidate.weak_score:>4.0f} "
            f"{candidate.giant_count:>2} {candidate.beatable_count:>2} {candidate.indie_count:>3} "
            f"{candidate.ev_usd:>7.0f} {candidate.owned_ev_usd:>7.0f} "
            f"{candidate.roi_multiple:>5.1f} {breakeven:>3} {candidate.decision:<11}"
        )


def print_projection(candidate: Candidate, args: argparse.Namespace) -> None:
    owned = candidate.decision == "BUILD-OWNED"
    projection = candidate.owned_projection if owned else candidate.projection
    result = {
        "projection": projection,
        "monthly_clicks": projection[-1]["clicks"] if projection else 0.0,
        "monthly_revenue_usd": projection[-1]["revenue_usd"] if projection else 0.0,
        "breakeven_month": candidate.owned_breakeven_month if owned else candidate.breakeven_month,
    }
    print(
        f"\nProjection: {candidate.keyword} -> "
        f"{args.owned_domain if owned else candidate.domain} [{candidate.monetization}] "
        f"(EV ${candidate.owned_ev_low_usd if owned else candidate.ev_low_usd:.0f} / "
        f"${candidate.owned_ev_usd if owned else candidate.ev_usd:.0f} / "
        f"${candidate.owned_ev_high_usd if owned else candidate.ev_high_usd:.0f})"
    )
    if candidate.decision == "BUILD-OWNED":
        print(
            f"Owned hub: {args.owned_domain} EV ${candidate.owned_ev_usd:.0f} "
            f"({candidate.owned_roi_multiple:.1f}x, no domain purchase)"
        )
    print(f"Revenue paths: {candidate.revenue_paths}")
    print(f"{'month':>5} {'clicks':>8} {'rev$':>9} {'net$':>9} {'cum$':>10}")
    marks = {1, 4, 7, 13, 24, 36, args.horizon}
    for row in result["projection"]:
        if int(row["month"]) in marks:
            print(
                f"{int(row['month']):>5} {row['clicks']:>8.0f} {row['revenue_usd']:>9.2f} "
                f"{row['net_usd']:>9.2f} {row['cumulative_net_usd']:>10.2f}"
            )
    graduation = (
        f", graduated month {candidate.graduated_month} at ${candidate.graduation_rpm:.0f} RPM"
        if candidate.graduated_month
        else ""
    )
    print(
        f"Steady: {result['monthly_clicks']:.0f} clicks/mo, ${result['monthly_revenue_usd']:.0f}/mo, "
        f"breakeven month {result['breakeven_month']}{graduation}"
    )


def write_outputs(
    candidates: list[Candidate], args: argparse.Namespace, finalists: list[Candidate] | None = None
) -> tuple[Path, Path]:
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
            {
                "generated_at": datetime.now(UTC).isoformat(),
                "model": "domain-level v2.0",
                "tag": args.tag,
                "core_update": "December 2026 core update window",
                "candidates": [asdict(candidate) for candidate in candidates],
                "finalists": [
                    {
                        "keyword": candidate.keyword,
                        "volume": candidate.volume,
                        "google_volume": candidate.google_volume,
                        "cpc": candidate.cpc,
                        "archetype": candidate.archetype,
                        "decision": candidate.decision,
                        "reason": candidate.reason,
                        "domain": candidate.domain,
                        "domain_status": candidate.domain_status,
                        "domain_reason": candidate.domain_reason,
                        "owned_ev_usd": candidate.owned_ev_usd,
                        "revenue_paths": candidate.revenue_paths,
                    }
                    for candidate in (finalists or [])
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return csv_path, json_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Domain-level EV for exact-match utility domains.")
    parser.add_argument("--seeds", default="")
    parser.add_argument("--lane", choices=("display", "b2b", "mixed", "archetype", LEAD_GEN_LANE), default="display")
    parser.add_argument("--lead-value", type=float, default=0.0, help="override per-trade lead value")
    parser.add_argument("--lead-conv", type=float, default=0.0, help="override lead conversion rate")
    parser.add_argument("--lead-ctr", type=float, default=0.08)
    parser.add_argument("--lead-p-fail", type=float, default=0.45)
    parser.add_argument("--stage1-test-budget", type=float, default=50.0)
    parser.add_argument("--local-capture", type=float, default=0.35)
    parser.add_argument("--maps-depth", type=int, default=100)
    parser.add_argument("--maps-min-businesses", type=int, default=12)
    parser.add_argument("--cluster-siblings", type=int, default=5)
    parser.add_argument("--archetypes", default="", help="comma list: display,document,directory,comparison,lookup")
    parser.add_argument("--sites", default="", help="comma list of operator domains for keywords_for_site discovery")
    parser.add_argument("--tag", default="")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--exact", action="store_true")
    parser.add_argument("--min-volume", type=float, default=300.0)
    parser.add_argument("--location-code", type=int, default=2840)
    parser.add_argument("--language-code", default="en")
    parser.add_argument("--clickstream-top", type=int, default=12)
    parser.add_argument("--clickstream-checks", type=int, default=24)
    parser.add_argument("--no-clickstream", dest="clickstream_top", action="store_const", const=0)
    parser.add_argument("--min-cpc", type=float, default=0.2)
    parser.add_argument("--tlds", default=".com,.org,.io")
    parser.add_argument("--max-price", type=float, default=15.0)
    parser.add_argument("--max-domain-length", type=int, default=24, help="slug chars before the TLD")
    parser.add_argument("--pmd-suffixes", default="kit,hub,hq,desk,pro,base")
    parser.add_argument("--no-pmd", dest="pmd_suffixes", action="store_const", const="")
    parser.add_argument("--pmd-top", type=int, default=20)
    parser.add_argument("--pmd-ctr-penalty", type=float, default=0.9)
    parser.add_argument("--owned-domain", default="", help="compare against an existing owned hub")
    parser.add_argument("--owned-p-fail", type=float, default=0.35)
    parser.add_argument("--owned-ctr-mult", type=float, default=1.3)
    parser.add_argument("--exit-multiple", type=float, default=0.0, help="resale multiple of final monthly revenue")
    parser.add_argument("--max-domains", type=int, default=25)
    parser.add_argument("--max-check", type=int, default=80, help="domain names to screen for availability")
    parser.add_argument("--no-dns-prefilter", dest="dns_prefilter", action="store_false")
    parser.add_argument("--max-serp", type=int, default=10)
    parser.add_argument("--serp-mode", choices=("live", "queue", "off"), default="live")
    parser.add_argument("--serp-samples", type=int, default=3, help="live SERP snapshots per keyword; worst is scored")
    parser.add_argument("--serp-wait", type=int, default=300)
    parser.add_argument("--cheap-pass", action="store_true")
    parser.add_argument("--lag-months", type=int, default=0)
    parser.add_argument("--probe", action="store_true", help="label a calibration experiment PROBE instead of SKIP")
    parser.add_argument("--debug-serp", action="store_true")
    parser.add_argument("--horizon", type=int, default=36)
    parser.add_argument("--build-hours", type=float, default=6.0)
    parser.add_argument("--hourly-rate", type=float, default=60.0)
    parser.add_argument("--base-ctr", type=float, default=None)
    parser.add_argument("--p-fail", type=float, default=None)
    parser.add_argument("--rpm-affiliate", type=float, default=None)
    parser.add_argument("--graduation-rpm", type=float, default=None)
    parser.add_argument("--graduation-sessions", type=int, default=GRADUATION_SESSIONS)
    parser.add_argument("--graduation-month", type=int, default=GRADUATION_MIN_MONTH)
    parser.add_argument("--rpm-adsterra", type=float, default=None)
    parser.add_argument("--min-weak-score", type=float, default=MIN_WEAK_SCORE)
    parser.add_argument("--min-roi", type=float, default=1.0)
    parser.add_argument("--calibration", default="")
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--out", default="~/.seo_fleet/emd_hunter")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def seeds_from(args: argparse.Namespace) -> list[str]:
    if args.seeds.strip():
        return [seed.strip() for seed in args.seeds.split(",") if seed.strip()]
    if args.lane == "b2b":
        return list(B2B_SEEDS)
    if args.lane == "archetype":
        return list(ARCHETYPE_SEEDS)
    if args.lane == LEAD_GEN_LANE:
        return list(LEAD_GEN_SEEDS)
    if args.lane == "mixed":
        return list(DEFAULT_SEEDS) + list(B2B_SEEDS)
    return list(DEFAULT_SEEDS)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    calibration = load_calibration(args.calibration)
    rpm_tiers = {**RPM_TIERS, **(calibration.get("rpm_tiers") or {})}
    rpm_tiers["affiliate_b2b"] = args.rpm_affiliate or rpm_tiers["affiliate_b2b"]
    rpm_tiers["adsterra"] = args.rpm_adsterra or rpm_tiers["adsterra"]
    args.base_ctr = args.base_ctr if args.base_ctr is not None else float(calibration.get("base_ctr", BASE_CTR))
    args.p_fail = args.p_fail if args.p_fail is not None else float(calibration.get("p_fail", P_FAIL))
    seeds = seeds_from(args)
    if args.dry_run:
        print_plan(seeds, args)
        return 0

    login, password = resolve_credentials()
    client = DataForSEOClient(login, password)
    rows = fetch_rows(client, seeds, args)
    candidates = build_candidates(rows, args)
    if args.archetypes:
        allowed = {value.strip() for value in args.archetypes.split(",") if value.strip()}
        candidates = [candidate for candidate in candidates if archetype_for(candidate.keyword) in allowed]
        print(f"Archetypes {sorted(allowed)}: {len(candidates)} candidates", flush=True)
    print(f"Labs: {len(candidates)} qualifying utility keywords", flush=True)
    if not candidates:
        print("No qualifying keywords. Lower --min-volume/--min-cpc or add seeds.")
        return 1

    candidates = verify_exact_volumes(client, candidates, args)
    before = len(candidates)
    candidates = dedupe_volume_buckets(candidates)
    print(
        f"Exact volume: {len(candidates)} phrases confirmed >= {args.min_volume:.0f}/mo "
        f"({before - len(candidates)} bucketed variants merged)",
        flush=True,
    )
    if args.lane == LEAD_GEN_LANE:
        collapse_lead_gen_clusters(candidates, top=args.cluster_siblings)
    if not candidates:
        return 1

    tld_list = [t if t.startswith(".") else f".{t}" for t in args.tlds.split(",") if t.strip()]
    candidates.sort(key=lambda candidate: candidate.volume * max(candidate.cpc, 0.3), reverse=True)
    check_pool = candidates[: args.max_check]
    if args.dns_prefilter:
        names = [f"{candidate.slug}{tld}" for candidate in check_pool for tld in tld_list]
        free = set(prefilter_unregistered(names))
        before_dns = len(check_pool)
        check_pool = [
            candidate for candidate in check_pool if any(f"{candidate.slug}{tld}" in free for tld in tld_list)
        ]
        print(
            f"DNS: {len(check_pool)}/{before_dns} keywords have an unregistered name ({len(names)} checked)",
            flush=True,
        )
    if not check_pool:
        print("DNS: every checked name is registered. Increase --max-check or add long-tail seeds.", flush=True)
        write_outputs([], args, finalists=[])
        return 1

    offers = assign_domains(check_pool, tld_list, max_price=args.max_price)
    if offers and not any(offer["price_source"] == "cloudflare" for offer in offers):
        cf_configured = bool(
            (os.environ.get("CLOUDFLARE_REGISTRAR_API_TOKEN") or os.environ.get("CLOUDFLARE_API_TOKEN"))
            and (os.environ.get("CLOUDFLARE_REGISTRAR_ACCOUNT_ID") or os.environ.get("CLOUDFLARE_ACCOUNT_ID"))
        )
        if cf_configured:
            print("Cloudflare Registrar check refused (token lacks Registrar scope); prices are estimates.", flush=True)
    for candidate, found in zip(check_pool, offers, strict=True):
        candidate.domain = found["domain"]
        candidate.domain_status = found["status"]
        candidate.domain_reason = found["reason"]
        candidate.tld = found["tld"]
        candidate.domain_price_usd = found["price"]
        candidate.domain_renewal_usd = found["renewal"]
        candidate.price_source = found["price_source"]
        candidate.premium = found["premium"]
    if args.pmd_suffixes and not args.owned_domain:
        suffixes = [suffix.strip() for suffix in args.pmd_suffixes.split(",") if suffix.strip()]
        pmd_pool = generate_pmds(
            check_pool,
            suffixes,
            ctr_penalty=args.pmd_ctr_penalty,
            limit=max(1, args.pmd_top) * max(1, len(suffixes)),
        )
        if pmd_pool:
            pmd_names = [f"{candidate.slug}{tld}" for candidate in pmd_pool for tld in tld_list]
            free = set(prefilter_unregistered(pmd_names))
            pmd_pool = [
                candidate for candidate in pmd_pool if any(f"{candidate.slug}{tld}" in free for tld in tld_list)
            ]
        if pmd_pool:
            pmd_offers = assign_domains(pmd_pool, tld_list, max_price=args.max_price)
            for candidate, found in zip(pmd_pool, pmd_offers, strict=True):
                candidate.domain = found["domain"]
                candidate.domain_status = found["status"]
                candidate.domain_reason = found["reason"]
                candidate.tld = found["tld"]
                candidate.domain_price_usd = found["price"]
                candidate.domain_renewal_usd = found["renewal"]
                candidate.price_source = found["price_source"]
                candidate.premium = found["premium"]
            check_pool.extend(pmd_pool)
            print(
                f"PMD: {len(pmd_pool)} names checked, "
                f"{sum(1 for candidate in pmd_pool if candidate.domain_status == 'available')} available",
                flush=True,
            )
    registrar_pool = check_pool
    available = [candidate for candidate in registrar_pool if candidate.domain_status == "available"]
    available = dedupe_by_keyword(available)
    # An owned hub does not need the EMD, so keep taken/premium rows for the
    # owned-vs-EMD comparison instead of dropping them at the registrar gate.
    candidates = registrar_pool if args.owned_domain else available
    print(
        f"Registrar: {len(available)} available under ${args.max_price:.0f}"
        + (f"; {len(candidates)} scored for owned hub" if args.owned_domain else ""),
        flush=True,
    )
    if not candidates:
        print("Registrar outcomes for the checked names:", flush=True)
        for candidate in registrar_pool:
            print(
                f"  {candidate.domain_status:<10} {candidate.keyword} -> {candidate.domain} "
                f"({candidate.domain_reason or candidate.price_source})",
                flush=True,
            )
    wanted = registrar_pool

    if args.cheap_pass:
        for candidate in candidates:
            candidate.decision, candidate.reason = "CANDIDATE", "cheap pass: SERP + authority not bought"
        candidates.sort(key=lambda candidate: candidate.volume * max(candidate.cpc, 0.3), reverse=True)
        print_table(candidates, args.top)
        write_outputs(candidates, args, finalists=wanted)
        return 0

    candidates = apply_clickstream(client, candidates, args)
    if not candidates:
        print("Clickstream: no candidate survived the real-volume floor. Do not buy a domain.", flush=True)
        write_outputs([], args, finalists=wanted)
        return 1
    print(f"Clickstream: {len(candidates)} finalists above {args.min_volume:.0f}/mo", flush=True)
    if args.lane == LEAD_GEN_LANE:
        attach_maps_liquidity(client, candidates, args)
        liquid = sum(1 for candidate in candidates if candidate.maps_liquidity_ok)
        print(
            f"Maps liquidity: {liquid}/{len(candidates)} metros have >= {args.maps_min_businesses} businesses",
            flush=True,
        )
    candidates.sort(key=lambda candidate: candidate.volume * max(candidate.cpc, 0.3), reverse=True)
    candidates = candidates[: args.max_domains]

    attach_serp(client, candidates[: args.max_serp], args)
    with_serp = [candidate for candidate in candidates if candidate.serp_evidence]
    print(f"SERP: {len(with_serp)} scored", flush=True)
    if with_serp:
        print("Authority: bulk root-domain ranks + referring domains + spam", flush=True)
        authority = attach_authority(client, with_serp)
        for candidate in with_serp:
            apply_authority(candidate, authority)
        for candidate in with_serp:
            wayback = wayback_check(candidate.domain)
            candidate.wayback_captures = int(wayback["captures"])
            candidate.wayback_spam = list(wayback["spam_hits"])
            candidate.wayback_status = str(wayback["status"])
            time.sleep(0.3)

    # One opportunity per SERP cluster; volume is the bucket max, never the sum.
    if args.debug_serp:
        print_debug(with_serp, authority)

    duplicates = apply_clusters(with_serp)

    for candidate in candidates:
        season = seasonality(candidate.monthly_searches)
        candidate.seasonality_ratio = float(season["ratio"])
        candidate.peak_month = season["peak_month"]
        candidate.launch_month = season["launch_month"]
        candidate.seasonal = bool(season["seasonal"])
        candidate.programmatic = programmatic_potential(candidate.keyword)
        score_candidate(candidate, args, base_ctr=args.base_ctr, p_fail=args.p_fail, rpm_tiers=rpm_tiers)
        if id(candidate) in duplicates:
            candidate.decision = "SKIP"
            candidate.reason = f"same SERP cluster as {duplicates[id(candidate)]}"

    candidates.sort(key=lambda candidate: candidate.ev_usd, reverse=True)
    print_table(candidates, args.top)
    skips = [candidate for candidate in candidates if candidate.decision == "SKIP" and candidate.reason][:5]
    for candidate in skips:
        print(f"  SKIP {candidate.keyword}: {candidate.reason}")
    buildable = [candidate for candidate in candidates if candidate.decision in BUILD_DECISIONS]
    if buildable:
        print_projection(buildable[0], args)
        print("\nDistribution: " + " | ".join(DISTRIBUTION_PLAYBOOK))
    else:
        print("\nNo BUILD-grade candidate. Do not buy a domain on this run.")
    csv_path, json_path = write_outputs(candidates, args, finalists=wanted)
    print(f"\nWrote {csv_path}\nWrote {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
