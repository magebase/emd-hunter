"""Domain-level EV model + funnel contracts for emd-hunter v1.1 (no network)."""

from __future__ import annotations

import json
import urllib.error

import emd_hunter as hunter
import pytest
from emd_hunter import (
    Candidate,
    CloudflareCheck,
    analyze_serp,
    apply_authority,
    apply_clusters,
    cloudflare_domain_check,
    coverage_terms,
    ctr_for,
    evaluate,
    find_domain,
    load_calibration,
    monetization_for,
    parse_args,
    programmatic_potential,
    qualifies,
    ramp_fraction,
    rdap_status,
    seasonality,
    title_signals,
    wayback_check,
    weak_serp_score,
)


class _Response:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, _size=-1):
        return b"{}"


def _http_error(code):
    def _opener(*_args, **_kwargs):
        raise urllib.error.HTTPError("https://rdap.org/domain/x.com", code, "err", {}, None)

    return _opener


def _registered(*_args, **_kwargs):
    return _Response()


def make_candidate(**overrides) -> Candidate:
    values = {
        "keyword": "iban checker",
        "volume": 100_000,
        "cpc": 5.0,
        "slug": "ibanchecker",
        "domain": "ibanchecker.com",
        "tld": ".com",
        "domain_status": "available",
        "domain_price_usd": 11.0,
        "serp_evidence": True,
    }
    values.update(overrides)
    return Candidate(**values)


def test_ctr_haircuts_stack_and_tld_penalty_applies():
    clean = ctr_for(base_ctr=0.06, aio=False, paid_count=0, answer_box=False, tld=".com")
    assert clean == pytest.approx(0.06)
    assert ctr_for(base_ctr=0.06, aio=True, paid_count=0, answer_box=False, tld=".com") == pytest.approx(0.036)
    assert ctr_for(base_ctr=0.06, aio=True, paid_count=3, answer_box=False, tld=".com") == pytest.approx(0.0252)
    assert ctr_for(base_ctr=0.06, aio=True, paid_count=3, answer_box=True, tld=".com") == pytest.approx(0.01008)
    assert ctr_for(base_ctr=0.06, aio=False, paid_count=0, answer_box=False, tld=".org") == pytest.approx(0.051)


def test_monetization_tiers_follow_cpc_and_buyer_intent():
    assert monetization_for(0.4, "json formatter") == "adsterra"
    assert monetization_for(2.0, "pdf converter") == "adsterra"
    # Adsterra does not pay a topic premium; only the graduation RPM is contextual.
    assert monetization_for(2.0, "sod calculator") == "adsterra"
    assert hunter.vertical_for("square footage converter") == "home_garden"
    assert hunter.vertical_for("square root calculator") == "general"
    # A consumer checking their paycheck is not a B2B buyer, whatever the CPC.
    assert monetization_for(10.94, "tx paycheck calculator") == "adsterra"
    assert monetization_for(10.94, "employer payroll cost calculator") == "affiliate_b2b"


def test_ramp_matches_the_agreed_curve():
    assert ramp_fraction(1) == pytest.approx(0.05)
    assert ramp_fraction(3) == pytest.approx(0.05)
    assert ramp_fraction(4) == pytest.approx(0.30)
    assert ramp_fraction(7) == pytest.approx(0.75)
    assert ramp_fraction(13) == pytest.approx(1.0)
    assert ramp_fraction(36) == pytest.approx(1.0)


def test_ev_uses_risk_adjusted_formula_not_page_one_fantasy():
    result = evaluate(
        volume=33_100,
        cpc=11.0,
        aio=True,
        paid_count=0,
        answer_box=False,
        tld=".com",
        domain_annual_usd=11.0,
        setup_cost_usd=371.0,
        base_ctr=0.06,
        p_fail=0.65,
        rpm_tiers=hunter.RPM_TIERS,
        keyword="employer payroll cost calculator",
    )
    opex = sum(row["opex_usd"] for row in result["projection"])
    assert result["monetization"] == "affiliate_b2b"
    assert result["rpm_usd"] == 35.0
    assert result["ctr"] == pytest.approx(0.036)
    assert result["ev_usd"] == pytest.approx(0.35 * (result["gross_36m_usd"] - opex) - 371.0, abs=0.02)
    # Six percent CTR at 35 RPM must not look like the old $6,800 "expected value".
    assert result["ev_usd"] < 1_000


def test_low_volume_high_cpc_is_negative_ev():
    result = evaluate(
        volume=300,
        cpc=10.0,
        aio=False,
        paid_count=0,
        answer_box=False,
        tld=".com",
        domain_annual_usd=11.0,
        setup_cost_usd=371.0,
        base_ctr=0.06,
        p_fail=0.65,
        rpm_tiers=hunter.RPM_TIERS,
    )
    assert result["ev_usd"] < 0


def test_eight_giants_force_skip():
    candidate = make_candidate(volume=100_000, cpc=5.0)
    candidate.top_domain_list = [f"giant{i}.com" for i in range(8)] + ["small1.com", "small2.com"]
    candidate.top_titles = ["payroll software"] * 10
    candidate.unoptimized_flags = [False] * 10
    candidate.title_match_rate = 1.0
    candidate.forum_count = 0
    authority = {f"giant{i}.com": {"dr": 80.0, "rd": 10_000.0} for i in range(8)}
    authority.update({"small1.com": {"dr": 10.0, "rd": 20.0}, "small2.com": {"dr": 10.0, "rd": 20.0}})
    apply_authority(candidate, authority)
    assert candidate.giant_count == 8
    hunter.score_candidate(candidate, parse_args([]), base_ctr=0.06, p_fail=0.65, rpm_tiers=hunter.RPM_TIERS)
    assert candidate.decision == "SKIP"
    assert "giants" in candidate.reason


def test_beatable_serp_with_real_demand_is_build():
    candidate = make_candidate(keyword="tile calculator", volume=300_000, cpc=5.0)
    candidate.top_domain_list = [f"small{i}.com" for i in range(10)]
    candidate.top_titles = ["unrelated page title"] * 10
    candidate.unoptimized_flags = [True] * 10
    candidate.title_match_rate = 0.0
    candidate.forum_count = 2
    authority = {f"small{i}.com": {"dr": 10.0, "rd": 20.0} for i in range(10)}
    apply_authority(candidate, authority)
    assert candidate.beatable_count == 10
    assert candidate.weak_score >= 80
    hunter.score_candidate(candidate, parse_args([]), base_ctr=0.06, p_fail=0.65, rpm_tiers=hunter.RPM_TIERS)
    assert candidate.ev_usd > 0
    assert candidate.decision == "BUILD"


def test_serp_overlap_clusters_and_uses_bucket_max_volume():
    first = make_candidate(
        keyword="ny payroll calculator", volume=33_100, top_domain_list=[f"a{i}.com" for i in range(6)]
    )
    second = make_candidate(keyword="pay calculator ny", volume=33_100, top_domain_list=[f"a{i}.com" for i in range(6)])
    third = make_candidate(keyword="vat calculator", volume=9_900, top_domain_list=[f"b{i}.com" for i in range(6)])
    duplicates = apply_clusters([first, second, third])
    assert id(second) in duplicates
    assert id(third) not in duplicates
    assert first.cluster_size == 2
    assert first.volume == 33_100


def test_three_shared_urls_do_not_cluster():
    first = make_candidate(keyword="one calculator", top_domain_list=["a.com", "b.com", "c.com", "d.com"])
    second = make_candidate(keyword="two calculator", top_domain_list=["a.com", "b.com", "c.com", "e.com"])
    assert apply_clusters([first, second]) == {}


def test_wayback_spam_tokens_reject_used_domains(monkeypatch):
    body = json.dumps([["original"], ["http://casino-example.com/slot"], ["http://x.com/page"]]).encode()

    def opener(_request, timeout=12.0):
        return type(
            "R",
            (),
            {"__enter__": lambda self: self, "__exit__": lambda self, *a: False, "read": lambda self, n=-1: body},
        )()

    result = wayback_check("casino-example.com", opener=opener)
    assert result["captures"] == 2
    assert "casino" in result["spam_hits"]


def test_wayback_failure_is_unknown_not_clean(monkeypatch):
    def opener(_request, timeout=12.0):
        raise OSError("network down")

    assert wayback_check("x.com", opener=opener)["status"] == "unknown"


def test_rdap_classifies_404_available_and_fails_closed(monkeypatch):
    monkeypatch.setattr(hunter.time, "sleep", lambda _s: None)
    assert rdap_status("x.com", opener=_http_error(404)) == "available"
    assert rdap_status("x.com", opener=_registered) == "taken"
    assert rdap_status("x.com", opener=_http_error(503)) == "unknown"


def test_cloudflare_check_reads_registrable_tier_and_price(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "t")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "a")

    def transport(url, body, headers):
        assert "/registrar/domain-check" in url
        assert headers["Authorization"] == "Bearer t"
        return {
            "success": True,
            "result": {
                "domains": [
                    {
                        "name": "PremiumCalc.com",
                        "registrable": True,
                        "tier": "premium",
                        "pricing": {"registration_cost": "2500.00"},
                    },
                    {
                        "name": "premiumcalc.org",
                        "registrable": True,
                        "tier": "standard",
                        "pricing": {"registration_cost": "12.50"},
                    },
                ]
            },
        }

    check = cloudflare_domain_check(["premiumcalc.com", "premiumcalc.org"], transport=transport)
    assert check.ok is True
    assert check.rows["premiumcalc.com"]["premium"] is True
    assert check.rows["premiumcalc.org"]["price"] == pytest.approx(12.5)
    found = find_domain("premiumcalc", [".com", ".org"], max_price=15, cf_check=check, pause=0)
    assert found["tld"] == ".org"
    assert found["price_source"] == "cloudflare"


def test_cloudflare_failure_falls_back_to_rdap(monkeypatch):
    monkeypatch.setattr(hunter.time, "sleep", lambda _s: None)
    failed = cloudflare_domain_check(["x.com"], transport=lambda *_: {"success": False})
    assert failed.ok is False
    found = find_domain("x", [".com"], max_price=15, cf_check=failed, opener=_http_error(404), pause=0)
    assert found["status"] == "available"
    assert found["price_source"] == "estimate"


def test_programmatic_potential_flags_state_and_year_pages():
    assert programmatic_potential("ny payroll calculator").startswith("high")
    assert programmatic_potential("vat calculator 2026").startswith("high")
    assert programmatic_potential("json formatter") == "low"


def test_noise_middle_word_is_a_synonym_bucket_but_real_phrases_pass():
    items = [
        {
            "type": "organic",
            "domain": f"site{i}.com",
            "url": f"https://site{i}.com/x",
            "title": "Concrete Calculator: Yards, Bags, Weight & Cost",
        }
        for i in range(10)
    ]
    figuring = analyze_serp(items, "concrete figuring calculator")
    assert figuring["core_present"] is True
    assert figuring["phrase_exact"] is False
    yardage = analyze_serp(items, "concrete yardage calculator")
    assert yardage["core_present"] is True
    assert yardage["phrase_exact"] is False
    exact = analyze_serp(items, "concrete calculator")
    assert exact["phrase_exact"] is True


def test_branded_tool_is_rejected():
    ok, reason = qualifies("desmos scientific calculator", volume=368_000, cpc=3.69, min_volume=300, min_cpc=0.2)
    assert not ok
    assert "brand" in reason


def test_synonym_bucket_detected_when_top3_titles_miss_the_core_noun():
    items = [
        {
            "type": "organic",
            "domain": f"site{i}.com",
            "url": f"https://site{i}.com/x",
            "title": "Sales Tax Calculator - Calculate State Tax",
        }
        for i in range(10)
    ]
    analysis = analyze_serp(items, "retail taxes calculator")
    assert analysis["core_present"] is False
    items[0]["title"] = "Retail Tax Calculator"
    assert analyze_serp(items, "retail taxes calculator")["core_present"] is False
    items[1]["title"] = "Retail Taxes Calculator - State Sales Tax"
    assert analyze_serp(items, "retail taxes calculator")["core_present"] is True


def test_state_core_terms_accept_full_state_name_in_titles():
    items = [
        {
            "type": "organic",
            "domain": f"site{i}.com",
            "url": f"https://site{i}.com/x",
            "title": "Texas Paycheck Calculator",
        }
        for i in range(10)
    ]
    assert analyze_serp(items, "tx paycheck calculator")["core_present"] is True
    assert coverage_terms("tx paycheck calculator") == set()


def test_title_signals_flag_stale_and_bloated_results():
    signals = title_signals(
        [
            "Payroll Calculator 2019",
            "Free Calculator | Payroll | Tax | Pay | Salary | 2026",
            "Calculator 2024",
            "Calculator",
        ]
    )
    assert signals["stale_count"] == 2
    assert signals["bloated_count"] == 1


def test_indie_site_in_top5_boosts_weak_score():
    analysis = {
        "domains": ["indie-tool.com"] + [f"giant{i}.com" for i in range(4)] + [f"small{i}.com" for i in range(5)],
        "titles": ["unrelated"] * 10,
        "unoptimized": [True] * 10,
        "title_match_rate": 0.0,
        "forum_count": 0,
        "aio": False,
        "answer_box": False,
        "paid_count": 0,
        "stale_count": 0,
        "bloated_count": 0,
        "organic_count": 10,
    }
    authority = {"indie-tool.com": {"dr": 15.0, "rd": 120.0}}
    authority.update({f"giant{i}.com": {"dr": 80.0, "rd": 10_000.0} for i in range(4)})
    authority.update({f"small{i}.com": {"dr": 10.0, "rd": 30.0} for i in range(5)})
    scored = weak_serp_score(analysis, authority)
    assert scored["indie_count"] == 1
    assert scored["weak_score"] >= 45


def test_monetization_lag_delays_the_first_revenue_month():
    lagged = evaluate(
        volume=100_000,
        cpc=5.0,
        aio=False,
        paid_count=0,
        answer_box=False,
        tld=".com",
        domain_annual_usd=11.0,
        setup_cost_usd=371.0,
        base_ctr=0.06,
        p_fail=0.65,
        rpm_tiers=hunter.RPM_TIERS,
        keyword="tile calculator",
        lag_months=2,
    )
    instant = evaluate(
        volume=100_000,
        cpc=5.0,
        aio=False,
        paid_count=0,
        answer_box=False,
        tld=".com",
        domain_annual_usd=11.0,
        setup_cost_usd=371.0,
        base_ctr=0.06,
        p_fail=0.65,
        rpm_tiers=hunter.RPM_TIERS,
        keyword="tile calculator",
        lag_months=0,
    )
    assert lagged["projection"][0]["revenue_usd"] == 0
    assert lagged["gross_36m_usd"] < instant["gross_36m_usd"]


def test_google_unit_converter_cuts_ctr_hard():
    plain = evaluate(
        volume=100_000,
        cpc=3.0,
        aio=False,
        paid_count=0,
        answer_box=False,
        tld=".com",
        domain_annual_usd=11.0,
        setup_cost_usd=371.0,
        base_ctr=0.06,
        p_fail=0.65,
        rpm_tiers=hunter.RPM_TIERS,
        keyword="sod calculator",
    )
    widget = evaluate(
        volume=100_000,
        cpc=3.0,
        aio=False,
        paid_count=0,
        answer_box=False,
        tld=".com",
        domain_annual_usd=11.0,
        setup_cost_usd=371.0,
        base_ctr=0.06,
        p_fail=0.65,
        rpm_tiers=hunter.RPM_TIERS,
        keyword="sod calculator",
        unit_converter=True,
    )
    assert widget["ctr"] == pytest.approx(plain["ctr"] * 0.3)


def test_seasonality_finds_peak_and_launch_month():
    monthly = [{"month": month, "search_volume": 100} for month in range(1, 13)]
    monthly[0]["search_volume"] = 400
    result = seasonality(monthly)
    assert result["peak_month"] == 1
    assert result["launch_month"] == 11
    assert result["seasonal"] is True


def test_calibration_file_overrides_defaults(tmp_path):
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps({"base_ctr": 0.041, "p_fail": 0.72, "rpm_tiers": {"adsterra_generic": 2.2}}))
    loaded = load_calibration(str(path))
    assert loaded["base_ctr"] == pytest.approx(0.041)
    assert loaded["p_fail"] == pytest.approx(0.72)


def test_qualifies_rejects_brands_long_slugs_and_noise_phrasing():
    assert qualifies("iban checker", volume=500, cpc=1, min_volume=300, min_cpc=0.2)[0]
    assert qualifies("ny payroll calculator", volume=500, cpc=1, min_volume=300, min_cpc=0.2)[0]
    assert not qualifies("shopify calculator", volume=5000, cpc=1, min_volume=300, min_cpc=0.2)[0]
    assert not qualifies("json formatter online free", volume=5000, cpc=1, min_volume=300, min_cpc=0.2)[0]
    assert not qualifies("calculator lender", volume=5000, cpc=1, min_volume=300, min_cpc=0.2)[0]
    assert not qualifies("loan calculator and", volume=5000, cpc=1, min_volume=300, min_cpc=0.2)[0]
    assert not qualifies("calculator for investing", volume=5000, cpc=1, min_volume=300, min_cpc=0.2)[0]
    assert not qualifies("calculator loan calculator", volume=673_000, cpc=3.16, min_volume=300, min_cpc=0.2)[0]


def test_cluster_key_collapses_state_and_pay_variants():
    assert hunter.cluster_key("ny payroll calculator") == hunter.cluster_key("nys pay calculator")
    assert hunter.cluster_key("ny payroll calculator") == hunter.cluster_key("pay calculator ny")
    assert hunter.cluster_key("maryland wage calculator") != hunter.cluster_key("ny payroll calculator")


def test_weak_score_penalizes_crowded_serp():
    analysis = {
        "domains": [f"small{i}.com" for i in range(10)],
        "titles": ["unrelated"] * 10,
        "unoptimized": [True] * 10,
        "title_match_rate": 0.0,
        "forum_count": 0,
        "aio": True,
        "answer_box": True,
        "paid_count": 3,
        "organic_count": 10,
    }
    authority = {f"small{i}.com": {"dr": 10.0, "rd": 20.0} for i in range(10)}
    scored = weak_serp_score(analysis, authority)
    assert scored["weak_score"] == pytest.approx(70.0)
    assert scored["indie_count"] == 5


def test_calibration_script_measures_ctr_fail_rate_and_rpm():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "calibrate.py"
    spec = importlib.util.spec_from_file_location("calibrate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rows = [
        {
            "impressions": "10000",
            "clicks": "500",
            "revenue_usd": "15",
            "months_since_launch": "6",
            "monetization": "adsterra",
        },
        {
            "impressions": "2000",
            "clicks": "0",
            "revenue_usd": "0",
            "months_since_launch": "7",
            "monetization": "adsterra",
        },
    ]
    result = module.calibrate(rows)
    assert result["base_ctr"] == pytest.approx(0.0417)
    assert result["p_fail"] == pytest.approx(0.5)
    assert result["rpm_tiers"]["adsterra"] == pytest.approx(30.0)


def test_bucket_dedupe_keeps_cleanest_phrasing_per_volume():
    noisy = make_candidate(keyword="loan calculators", volume=673_000, slug="loancalculators")
    clean = make_candidate(keyword="loan calculator", volume=673_000, slug="loancalculator")
    other_bucket = make_candidate(keyword="ca paycheck calculator", volume=60_500, slug="capaycheckcalculator")
    kept = hunter.dedupe_volume_buckets([noisy, clean, other_bucket])
    assert clean in kept
    assert noisy not in kept
    assert other_bucket in kept


def test_root_domain_handles_subdomains_and_two_part_suffixes():
    assert hunter.root_domain("blog.hrblock.com") == "hrblock.com"
    assert hunter.root_domain("www.adp.com") == "adp.com"
    assert hunter.root_domain("news.example.co.uk") == "example.co.uk"


def test_marginal_roi_is_skipped_even_when_ev_is_positive():
    candidate = make_candidate(volume=300_000, cpc=3.0)
    candidate.top_domain_list = [f"small{i}.com" for i in range(10)]
    candidate.top_titles = ["unrelated title"] * 10
    candidate.unoptimized_flags = [True] * 10
    candidate.title_match_rate = 0.0
    authority = {f"small{i}.com": {"dr": 10.0, "rd": 20.0} for i in range(10)}
    apply_authority(candidate, authority)
    hunter.score_candidate(
        candidate, parse_args(["--graduation-rpm", "0"]), base_ctr=0.06, p_fail=0.65, rpm_tiers=hunter.RPM_TIERS
    )
    assert candidate.ev_usd > 0
    assert candidate.roi_multiple < 1.0
    assert candidate.decision == "SKIP"
    assert "ROI" in candidate.reason


def test_registrar_token_is_preferred_over_the_broad_account_token(monkeypatch):
    seen = {}

    def transport(url, body, headers):
        seen["auth"] = headers["Authorization"]
        return {"success": True, "result": {"domains": []}}

    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "broad")
    monkeypatch.setenv("CLOUDFLARE_REGISTRAR_API_TOKEN", "registrar-only")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acct")
    cloudflare_domain_check(["x.com"], transport=transport)
    assert seen["auth"] == "Bearer registrar-only"


def test_cloudflare_credentials_can_come_from_env_credentials(monkeypatch):
    seen = {}

    def transport(url, body, headers):
        seen["auth"] = headers["Authorization"]
        return {"success": True, "result": {"domains": []}}

    for name in (
        "CLOUDFLARE_API_TOKEN",
        "CLOUDFLARE_REGISTRAR_API_TOKEN",
        "CLOUDFLARE_ACCOUNT_ID",
        "CLOUDFLARE_REGISTRAR_ACCOUNT_ID",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(
        hunter,
        "load_env_credentials_file",
        lambda: {"CLOUDFLARE_REGISTRAR_API_TOKEN": "from-file", "CLOUDFLARE_REGISTRAR_ACCOUNT_ID": "acct"},
    )
    cloudflare_domain_check(["x.com"], transport=transport)
    assert seen["auth"] == "Bearer from-file"


def test_cloudflare_definitive_false_never_falls_back_to_rdap():
    def opener(*_args, **_kwargs):
        raise AssertionError("RDAP must not be called after a definitive API answer")

    premium = CloudflareCheck(
        ok=True,
        rows={"x.com": {"available": False, "premium": True, "price": 0.0, "renewal": 0.0, "reason": "domain_premium"}},
    )
    assert find_domain("x", [".com"], max_price=15, cf_check=premium, opener=opener, pause=0)["status"] == "premium"

    taken = CloudflareCheck(
        ok=True,
        rows={
            "x.com": {
                "available": False,
                "premium": False,
                "price": 0.0,
                "renewal": 0.0,
                "reason": "domain_unavailable",
            }
        },
    )
    assert find_domain("x", [".com"], max_price=15, cf_check=taken, opener=opener, pause=0)["status"] == "taken"

    unsupported = CloudflareCheck(
        ok=True,
        rows={
            "x.com": {
                "available": False,
                "premium": False,
                "price": 0.0,
                "renewal": 0.0,
                "reason": "extension_not_supported_via_api",
            }
        },
    )
    result = find_domain("x", [".com"], max_price=15, cf_check=unsupported, opener=opener, pause=0)
    assert result["status"] == "unsupported"


def test_cloudflare_success_without_the_domain_is_unsupported_not_rdap():
    def opener(*_args, **_kwargs):
        raise AssertionError("RDAP must not be called when the API succeeded")

    check = CloudflareCheck(ok=True, rows={})
    found = find_domain("x", [".io"], max_price=15, cf_check=check, opener=opener, pause=0)
    assert found["status"] == "unsupported"
    assert found["price_source"] == "none"


def test_renewal_cost_drives_opex_not_the_first_year_price():
    candidate = make_candidate(keyword="tile calculator", volume=300_000, cpc=5.0)
    candidate.domain_price_usd = 9.0
    candidate.domain_renewal_usd = 24.0
    candidate.top_domain_list = [f"small{i}.com" for i in range(10)]
    candidate.top_titles = ["unrelated"] * 10
    candidate.unoptimized_flags = [True] * 10
    candidate.title_match_rate = 0.0
    authority = {f"small{i}.com": {"dr": 10.0, "rd": 20.0} for i in range(10)}
    apply_authority(candidate, authority)
    hunter.score_candidate(candidate, parse_args([]), base_ctr=0.06, p_fail=0.65, rpm_tiers=hunter.RPM_TIERS)
    assert candidate.projection[0]["opex_usd"] == pytest.approx(2.0)


def test_probe_labels_a_negative_ev_calibration_experiment():
    def candidate():
        item = make_candidate(keyword="tile calculator", volume=10_000, cpc=5.0)
        item.top_domain_list = [f"small{i}.com" for i in range(10)]
        item.top_titles = ["unrelated"] * 10
        item.unoptimized_flags = [True] * 10
        item.title_match_rate = 0.0
        authority = {f"small{i}.com": {"dr": 10.0, "rd": 20.0} for i in range(10)}
        apply_authority(item, authority)
        hunter.score_candidate(item, parse_args([]), base_ctr=0.06, p_fail=0.65, rpm_tiers=hunter.RPM_TIERS)
        return item

    strict = candidate()
    assert strict.ev_usd < 0
    assert strict.decision == "SKIP"

    probe = candidate()
    hunter.score_candidate(probe, parse_args(["--probe"]), base_ctr=0.06, p_fail=0.65, rpm_tiers=hunter.RPM_TIERS)
    assert probe.decision == "PROBE"
    assert "calibration probe" in probe.reason


def test_graduation_latches_when_clicks_cross_five_thousand():
    result = evaluate(
        volume=201_000,
        cpc=5.89,
        aio=False,
        paid_count=0,
        answer_box=False,
        tld=".com",
        domain_annual_usd=11.0,
        setup_cost_usd=371.0,
        base_ctr=0.06,
        p_fail=0.65,
        rpm_tiers=hunter.RPM_TIERS,
        keyword="square footage converter",
        tier="adsterra",
        graduation_rpm=10.0,
    )
    assert result["graduated_month"] == 7
    assert result["projection"][3]["rpm_usd"] == 3.0
    assert result["projection"][6]["rpm_usd"] == 10.0
    # Latch: a later month below the threshold keeps the graduated RPM.
    assert result["projection"][7]["rpm_usd"] == 10.0


def test_affiliate_tier_does_not_model_graduation():
    result = evaluate(
        volume=100_000,
        cpc=11.0,
        aio=False,
        paid_count=0,
        answer_box=False,
        tld=".com",
        domain_annual_usd=11.0,
        setup_cost_usd=371.0,
        base_ctr=0.06,
        p_fail=0.65,
        rpm_tiers=hunter.RPM_TIERS,
        keyword="employer payroll cost calculator",
        tier="affiliate_b2b",
        graduation_rpm=10.0,
    )
    assert result["graduated_month"] is None
    assert result["rpm_usd"] == 35.0


def test_clickstream_gate_drops_google_ads_bucket_volume():
    fake_client = type(
        "FakeClient",
        (),
        {
            "clickstream_volumes": lambda self, keywords, **kwargs: {
                "square footage converter": 183.0,
                "concrete calculator": 4_800.0,
            }
        },
    )()
    bucket = make_candidate(keyword="square footage converter", volume=201_000)
    real = make_candidate(keyword="concrete calculator", volume=9_900)
    args = parse_args(["--clickstream-top", "2", "--min-volume", "300"])
    kept = hunter.apply_clickstream(fake_client, [bucket, real], args)
    assert kept == [real]
    assert bucket.volume == 183
    assert bucket.google_volume == 201_000
    assert bucket.decision == "SKIP"
    assert "Google Ads bucket" in bucket.reason
    assert real.volume_source == "clickstream"


def test_archetype_detection_uses_artifacts_and_modifiers():
    assert hunter.archetype_for("invoice template") == "document"
    assert hunter.archetype_for("bill of sale form") == "document"
    assert hunter.archetype_for("contractors directory") == "directory"
    assert hunter.archetype_for("crm alternatives") == "comparison"
    assert hunter.archetype_for("hvac error codes") == "lookup"
    assert hunter.archetype_for("json formatter") == "display"
    assert hunter.archetype_for("qr code generator") == "display"


def test_archetype_modifiers_and_lower_volume_floors_pass_qualifies():
    assert qualifies("invoice template", volume=800, cpc=0.1, min_volume=300, min_cpc=0.2)[0]
    assert qualifies("contractors directory", volume=400, cpc=0.1, min_volume=300, min_cpc=0.2)[0]
    assert qualifies("crm alternatives", volume=900, cpc=1.0, min_volume=300, min_cpc=0.2)[0]
    assert not qualifies("notion alternatives", volume=9000, cpc=1.0, min_volume=300, min_cpc=0.2)[0]


def test_document_archetype_pays_per_export_not_rpm():
    result = evaluate(
        volume=20_000,
        cpc=1.0,
        aio=False,
        paid_count=0,
        answer_box=False,
        tld=".com",
        domain_annual_usd=11.0,
        setup_cost_usd=371.0,
        base_ctr=0.06,
        p_fail=0.65,
        rpm_tiers=hunter.RPM_TIERS,
        keyword="invoice template",
        tier="document",
        revenue_per_click=0.09,
    )
    assert result["monthly_revenue_usd"] == pytest.approx(108.0)
    assert result["ev_usd"] > 0


def test_directory_archetype_caps_monthly_lead_revenue():
    result = evaluate(
        volume=500_000,
        cpc=0.1,
        aio=False,
        paid_count=0,
        answer_box=False,
        tld=".com",
        domain_annual_usd=11.0,
        setup_cost_usd=371.0,
        base_ctr=0.06,
        p_fail=0.65,
        rpm_tiers=hunter.RPM_TIERS,
        keyword="contractors directory",
        tier="directory",
        revenue_per_click=0.60,
        monthly_cap=900.0,
    )
    assert result["monthly_revenue_usd"] == pytest.approx(900.0)
    assert result["projection"][0]["revenue_usd"] == pytest.approx(900.0)


def test_write_outputs_records_unavailable_finalists(tmp_path):
    candidate = make_candidate(keyword="invoice template", volume=4_800)
    candidate.archetype = hunter.archetype_for(candidate.keyword)
    candidate.domain = "invoicetemplate.com"
    candidate.domain_status = "taken"
    candidate.domain_reason = "domain_unavailable"
    args = parse_args(["--out", str(tmp_path)])
    _, json_path = hunter.write_outputs([], args, finalists=[candidate])
    payload = json.loads(json_path.read_text())
    assert payload["candidates"] == []
    assert payload["finalists"][0]["domain_reason"] == "domain_unavailable"
    assert payload["finalists"][0]["archetype"] == "document"


def test_government_form_is_display_not_paid_export():
    assert hunter.archetype_for("ds-11 form") == "display"
    assert hunter.archetype_for("i94 form") == "display"
    assert hunter.archetype_for("invoice template") == "document"
    assert hunter.archetype_for("lien waiver form") == "document"


def test_hyphenated_core_noun_matches_unhyphenated_title():
    assert hunter.coverage_terms("ds-11 form") == {"ds11"}
    analysis = hunter.analyze_serp(
        [
            {
                "type": "organic",
                "title": "DS11 Application",
                "url": "https://travel.state.gov/ds11",
                "domain": "travel.state.gov",
            },
            {"type": "organic", "title": "Form DS-11", "url": "https://example.com/ds-11", "domain": "example.com"},
        ],
        "ds-11 form",
    )
    assert analysis["core_present"] is True


def test_year_in_domain_is_rejected():
    ok, reason = qualifies("2026 payroll calculator", volume=5_000, cpc=1.0, min_volume=300, min_cpc=0.2)
    assert not ok
    assert reason == "year in domain"


def test_buyer_intent_lanes_get_a_softer_paid_density_penalty():
    display = ctr_for(base_ctr=0.06, aio=False, paid_count=3, answer_box=False, tld=".com", paid_penalty=0.7)
    directory = ctr_for(base_ctr=0.06, aio=False, paid_count=3, answer_box=False, tld=".com", paid_penalty=0.9)
    assert directory > display


def test_forum_in_top3_is_flagged():
    analysis = analyze_serp(
        [
            {
                "type": "organic",
                "title": "Invoice help",
                "url": "https://reddit.com/r/smallbusiness/x",
                "domain": "reddit.com",
            },
            {"type": "organic", "title": "Invoice template", "url": "https://example.com/a", "domain": "example.com"},
        ],
        "invoice template",
    )
    assert analysis["forum_top3"] is True


def test_exit_multiple_adds_terminal_value():
    common = dict(
        volume=20_000,
        cpc=1.0,
        aio=False,
        paid_count=0,
        answer_box=False,
        tld=".com",
        domain_annual_usd=11.0,
        setup_cost_usd=371.0,
        base_ctr=0.06,
        p_fail=0.65,
        rpm_tiers=hunter.RPM_TIERS,
        keyword="invoice template",
        tier="document",
        revenue_per_click=0.09,
    )
    without = evaluate(**common)
    with_exit = evaluate(**common, exit_multiple=30)
    assert with_exit["ev_usd"] > without["ev_usd"]
    assert with_exit["exit_value_usd"] == pytest.approx(without["projection"][-1]["revenue_usd"] * 30)


def test_owned_hub_flips_a_taken_emd_to_build_owned():
    candidate = make_candidate(
        keyword="invoice template", volume=20_000, cpc=1.0, domain="invoicetemplate.com", domain_status="taken"
    )
    candidate.weak_score = 70
    candidate.giant_count = 2
    candidate.synonym_bucket = False
    candidate.wayback_spam = []
    candidate.phrase_exact = True
    args = parse_args(["--owned-domain", "figiva.com", "--build-hours", "8"])
    scored = hunter.score_candidate(candidate, args, base_ctr=0.06, p_fail=0.65, rpm_tiers=hunter.RPM_TIERS)
    assert scored.decision == "BUILD-OWNED"
    assert scored.owned_ev_usd > scored.ev_usd
    assert scored.revenue_paths.startswith("paid PDF export")


def test_build_owned_is_a_build_decision():
    assert "BUILD-OWNED" in hunter.BUILD_DECISIONS


class _FakeDNSResponse:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_dns_prefilter_detects_registered_names():
    def opener(request, timeout=8):
        if "registered.com" in request.full_url:
            return _FakeDNSResponse({"Status": 0, "Answer": [{"type": 2, "data": "ns1.example."}]})
        return _FakeDNSResponse({"Status": 3})

    assert hunter.dns_has_ns("registered.com", opener=opener) is True
    assert hunter.dns_has_ns("free.com", opener=opener) is False
    assert hunter.prefilter_unregistered(["registered.com", "free.com"], opener=opener) == ["free.com"]


def _serp_analysis(domains):
    return analyze_serp(
        [
            {
                "type": "organic",
                "title": f"ATS friendly resume template {domain}",
                "url": f"https://{domain}/ats-template",
                "domain": domain,
            }
            for domain in domains
        ],
        "ats friendly resume template",
    )


def test_two_giants_in_top3_lower_the_weak_score():
    authority = {
        "giant1.com": {"dr": 70, "rd": 10_000},
        "giant2.com": {"dr": 70, "rd": 10_000},
        **{f"small{i}.com": {"dr": 10, "rd": 50} for i in range(6)},
    }
    top3 = _serp_analysis(["giant1.com", "giant2.com", *[f"small{i}.com" for i in range(6)]])
    deep = _serp_analysis([f"small{i}.com" for i in range(6)] + ["giant1.com", "giant2.com"])
    top3_score = hunter.weak_serp_score(top3, authority)
    deep_score = hunter.weak_serp_score(deep, authority)
    assert top3_score["top3_giants"] == 2
    assert top3_score["weak_score"] < deep_score["weak_score"]


def test_multi_sample_scores_the_worst_snapshot_and_flags_instability():
    authority = {
        "resume.io": {"dr": 41.9, "rd": 32_342},
        "cloud.microsoft": {"dr": 67.7, "rd": 303_669},
        "canva.com": {"dr": 69.1, "rd": 518_761},
        "reddit.com": {"dr": 80.0, "rd": 1_643_026},
        "resumeworded.com": {"dr": 37.4, "rd": 12_584},
        "resumegenius.com": {"dr": 44.7, "rd": 53_228},
        "youtube.com": {"dr": 100.0, "rd": 17_893_568},
        "enhancv.com": {"dr": 41.9, "rd": 30_933},
        **{f"small{i}.com": {"dr": 10, "rd": 50} for i in range(8)},
    }
    wall = _serp_analysis(
        [
            "resume.io",
            "word.cloud.microsoft",
            "canva.com",
            "reddit.com",
            "resumeworded.com",
            "resumegenius.com",
            "youtube.com",
            "enhancv.com",
        ]
    )
    open_serp = _serp_analysis([f"small{i}.com" for i in range(8)])
    candidate = make_candidate(keyword="ats friendly resume template", volume=17_464, domain_status="available")
    candidate.serp_evidence = True
    candidate.serp_samples = [open_serp, wall]
    candidate.serp_sample_count = 2
    apply_authority(candidate, authority)
    assert candidate.giant_count == 8
    assert candidate.serp_unstable is True
    assert candidate.serp_weak_range >= 20


def test_overlong_slug_is_skipped_before_ev():
    candidate = make_candidate(keyword="ats friendly resume template", volume=17_464)
    candidate.slug = "atsfriendlyresumetemplate"
    candidate.domain_status = "available"
    candidate.serp_evidence = True
    candidate.weak_score = 90
    candidate.giant_count = 2
    args = parse_args([])
    scored = hunter.score_candidate(candidate, args, base_ctr=0.06, p_fail=0.65, rpm_tiers=hunter.RPM_TIERS)
    assert scored.decision == "SKIP"
    assert "truncated on mobile" in scored.reason


def test_pmd_generation_skips_available_exact_and_caps_output():
    available = make_candidate(keyword="invoice template", domain_status="available")
    taken = make_candidate(keyword="invoice template", domain_status="taken")
    pmds = hunter.generate_pmds([available, taken], ["kit", "hub"], limit=10)
    assert len(pmds) == 2
    assert {pmd.slug for pmd in pmds} == {"ibancheckerkit", "ibancheckerhub"}
    assert all(pmd.domain_kind == "pmd" for pmd in pmds)


def test_dedupe_prefers_exact_then_shorter_pmd():
    exact = make_candidate(domain_kind="exact", slug="invoicetemplate")
    pmd = make_candidate(domain_kind="pmd", slug="invoicetemplatekit")
    assert hunter.dedupe_by_keyword([pmd, exact]) == [exact]
    shorter = make_candidate(domain_kind="pmd", slug="invoicehq")
    longer = make_candidate(domain_kind="pmd", slug="invoicetemplatehq")
    assert hunter.dedupe_by_keyword([longer, shorter]) == [shorter]


def test_pmd_ctr_penalty_lowers_ev():
    exact = make_candidate(keyword="invoice template", volume=20_000, cpc=1.0)
    pmd = make_candidate(keyword="invoice template", volume=20_000, cpc=1.0)
    pmd.domain_kind = "pmd"
    pmd.ctr_penalty = 0.9
    args = parse_args([])
    exact_scored = hunter.score_candidate(exact, args, base_ctr=0.06, p_fail=0.65, rpm_tiers=hunter.RPM_TIERS)
    pmd_scored = hunter.score_candidate(pmd, args, base_ctr=0.06, p_fail=0.65, rpm_tiers=hunter.RPM_TIERS)
    assert pmd_scored.ev_usd < exact_scored.ev_usd


def test_trademarked_brand_template_is_rejected():
    ok, reason = qualifies("avery label template", volume=23_198, cpc=1.08, min_volume=300, min_cpc=0.2)
    assert not ok
    assert reason == "brand/trademark token"


# ---------------------------------------------------------------- lead-gen lane


def test_lead_gen_lane_uses_stage1_option_and_lead_value():
    candidate = hunter.Candidate(
        keyword="septic pumping boise",
        volume=400,
        cpc=8.0,
        slug="septicpumpingboise",
        domain="septicpumpingboise.com",
        tld=".com",
        domain_status="available",
        domain_price_usd=11.17,
        weak_score=70.0,
        giant_count=1,
        serp_evidence=True,
        phrase_exact=True,
        lane="lead_gen",
    )
    hunter.score_candidate(
        candidate,
        hunter.parse_args(["--lane", "lead_gen", "--lead-value", "75"]),
        base_ctr=0.06,
        p_fail=0.65,
        rpm_tiers=hunter.RPM_TIERS,
    )
    assert candidate.archetype == "lead_gen"
    assert candidate.monthly_clicks == 11.2
    assert candidate.monthly_revenue_usd == pytest.approx(67.2, abs=1.0)
    assert candidate.ev_usd > 0


def test_lead_gen_lane_rejects_template_and_low_volume():
    assert hunter.qualifies("septic pumping boise", volume=200, cpc=1.0, min_volume=300, min_cpc=0.2, lane="lead_gen")[
        0
    ]
    assert not hunter.qualifies(
        "septic pumping template", volume=400, cpc=1.0, min_volume=300, min_cpc=0.2, lane="lead_gen"
    )[0]
    assert not hunter.qualifies(
        "septic pumping boise", volume=100, cpc=1.0, min_volume=300, min_cpc=0.2, lane="lead_gen"
    )[0]


def test_soft_aggregators_are_beatable_only_in_lead_gen():
    domains = ["yelp.com", "angi.com", "homeadvisor.com", "thumbtack.com", "boiseseptic.com"]
    analysis = {
        "domains": domains,
        "urls": [f"https://{domain}/x" for domain in domains],
        "titles": ["Septic pumping"] * 5,
        "unoptimized": [False] * 5,
        "title_match_rate": 1.0,
        "forum_count": 0,
        "forum_top3": False,
        "aio": False,
        "answer_box": False,
        "unit_converter": False,
        "paid_count": 0,
        "stale_count": 0,
        "bloated_count": 0,
        "organic_count": 5,
    }
    authority = {
        "yelp.com": {"dr": 90.0, "rd": 900000.0},
        "angi.com": {"dr": 85.0, "rd": 700000.0},
        "homeadvisor.com": {"dr": 85.0, "rd": 600000.0},
        "thumbtack.com": {"dr": 85.0, "rd": 500000.0},
        "boiseseptic.com": {"dr": 12.0, "rd": 40.0},
    }
    lead = hunter.weak_serp_score(analysis, authority, lane="lead_gen")
    display = hunter.weak_serp_score(analysis, authority)
    assert lead["giant_count"] == 0
    assert lead["soft_agg_count"] == 4
    assert lead["weak_score"] > display["weak_score"]


def test_publisher_payout_defaults_are_not_contractor_ad_costs():
    assert hunter.lead_value_for("septic pumping boise") == 14.0
    assert hunter.lead_value_for("garage floor epoxy installers") == 30.0
    assert hunter.lead_value_for("commercial hood cleaning") == 100.0


def test_local_capture_scales_national_lead_volume():
    candidate = hunter.Candidate(
        keyword="garage floor epoxy installers",
        volume=4576,
        cpc=14.66,
        slug="garagefloorepoxyinstallers",
        lane="lead_gen",
        domain="garagefloorepoxyinstallers.com",
        tld=".com",
        domain_status="available",
        domain_price_usd=11.17,
        weak_score=90.0,
        giant_count=1,
        serp_evidence=True,
        phrase_exact=True,
    )
    hunter.score_candidate(
        candidate,
        hunter.parse_args(["--lane", "lead_gen", "--local-capture", "0.35"]),
        base_ctr=0.06,
        p_fail=0.65,
        rpm_tiers=hunter.RPM_TIERS,
    )
    assert candidate.effective_volume == 1601.6


def test_lead_gen_cluster_volume_sums_same_metro_variants():
    base = dict(
        cpc=8.0,
        tld=".com",
        domain_status="available",
        serp_evidence=True,
        phrase_exact=True,
        lane="lead_gen",
    )
    candidates = [
        hunter.Candidate(keyword="septic pumping boise", volume=300, slug="septicpumpingboise", **base),
        hunter.Candidate(keyword="septic pumping boise cost", volume=200, slug="septicpumpingboisecost", **base),
        hunter.Candidate(keyword="septic pumping nampa", volume=150, slug="septicpumpingnampa", **base),
    ]
    hunter.collapse_lead_gen_clusters(candidates)
    assert candidates[0].cluster_volume == 500
    assert candidates[1].cluster_volume == 500
    assert candidates[2].cluster_volume == 150


def test_synonym_gate_stems_ing_to_the_core_noun():
    assert hunter.coverage_terms("subflooring repair") == {"subfloor"}
    assert hunter.coverage_terms("roofing repair") == {"roof"}


def test_lead_gen_accepts_a_28_char_exact_service_domain_with_ctr_haircut():
    assert hunter.qualifies(
        "garage floor epoxy installers", volume=4576, cpc=14.66, min_volume=300, min_cpc=0.2, lane="lead_gen"
    )[0]
    assert len(hunter.slugify("garage floor epoxy installers")) == 26
