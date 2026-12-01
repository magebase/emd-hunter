"""Domain-level EV model + funnel contracts for emd-hunter v1.1 (no network)."""

from __future__ import annotations

import json
import urllib.error

import emd_hunter as hunter
import pytest
from emd_hunter import (
    Candidate,
    apply_authority,
    apply_clusters,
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


def test_monetization_tiers_follow_cpc():
    assert monetization_for(0.4) == "adsterra_tier1"
    assert monetization_for(2.0) == "adsense_finance"
    assert monetization_for(8.0) == "affiliate_b2b"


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
    candidate = make_candidate(volume=150_000, cpc=5.0)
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
    second = make_candidate(
        keyword="pay calculator ny", volume=33_100, top_domain_list=[f"a{i}.com" for i in range(6)]
    )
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


def test_porkbun_premium_falls_through_to_next_tld(monkeypatch):
    monkeypatch.setenv("PORKBUN_API_KEY", "k")
    monkeypatch.setenv("PORKBUN_SECRET_KEY", "s")

    def transport(url, body):
        if "premiumcalc.com" in url:
            return {"response": {"avail": "yes", "premium": "yes", "price": "2500"}}
        return {"response": {"avail": "yes", "premium": "no", "price": "12.50"}}

    found = find_domain("premiumcalc", [".com", ".org"], max_price=15, porkbun_transport=transport, pause=0)
    assert found["tld"] == ".org"
    assert found["price"] == pytest.approx(12.5)
    assert found["price_source"] == "porkbun"


def test_programmatic_potential_flags_state_and_year_pages():
    assert programmatic_potential("ny payroll calculator").startswith("high")
    assert programmatic_potential("vat calculator 2026").startswith("high")
    assert programmatic_potential("json formatter") == "low"


def test_seasonality_finds_peak_and_launch_month():
    monthly = [{"month": month, "search_volume": 100} for month in range(1, 13)]
    monthly[0]["search_volume"] = 400
    result = seasonality(monthly)
    assert result["peak_month"] == 1
    assert result["launch_month"] == 11
    assert result["seasonal"] is True


def test_calibration_file_overrides_defaults(tmp_path):
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps({"base_ctr": 0.041, "p_fail": 0.72, "rpm_tiers": {"adsterra_tier1": 2.2}}))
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
    assert scored["weak_score"] == pytest.approx(60.0)


def test_calibration_script_measures_ctr_fail_rate_and_rpm():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "calibrate.py"
    spec = importlib.util.spec_from_file_location("calibrate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rows = [
        {"impressions": "10000", "clicks": "500", "revenue_usd": "15", "months_since_launch": "6",
         "monetization": "adsense_finance"},
        {"impressions": "2000", "clicks": "0", "revenue_usd": "0", "months_since_launch": "7",
         "monetization": "adsense_finance"},
    ]
    result = module.calibrate(rows)
    assert result["base_ctr"] == pytest.approx(0.0417)
    assert result["p_fail"] == pytest.approx(0.5)
    assert result["rpm_tiers"]["adsense_finance"] == pytest.approx(30.0)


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
    candidate = make_candidate(volume=60_000, cpc=3.0)
    candidate.top_domain_list = [f"small{i}.com" for i in range(10)]
    candidate.top_titles = ["unrelated title"] * 10
    candidate.unoptimized_flags = [True] * 10
    candidate.title_match_rate = 0.0
    authority = {f"small{i}.com": {"dr": 10.0, "rd": 20.0} for i in range(10)}
    apply_authority(candidate, authority)
    hunter.score_candidate(candidate, parse_args([]), base_ctr=0.06, p_fail=0.65, rpm_tiers=hunter.RPM_TIERS)
    assert candidate.ev_usd > 0
    assert candidate.roi_multiple < 1.0
    assert candidate.decision == "SKIP"
    assert "ROI" in candidate.reason
