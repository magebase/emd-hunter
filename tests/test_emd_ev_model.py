"""EV model + availability contracts for the EMD hunter (no network)."""

import urllib.error

import emd_hunter
from emd_hunter import (
    ad_rpm,
    evaluate,
    find_available_domain,
    project_months,
    qualifies,
    rdap_status,
    slugify,
    steady_state_ctr,
)


class _Response:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, _size=-1):
        return b"{"


def _http_error(code):
    def _opener(*_args, **_kwargs):
        raise urllib.error.HTTPError("https://rdap.org/domain/x.com", code, "err", {}, None)

    return _opener


def _registered(*_args, **_kwargs):
    return _Response()


def test_ctr_falls_with_difficulty_and_aio_cuts_it():
    easy = steady_state_ctr(kd=10, vuln_score=80, has_aio=False)
    hard = steady_state_ctr(kd=60, vuln_score=80, has_aio=False)
    assert easy > hard
    assert steady_state_ctr(kd=10, vuln_score=80, has_aio=True) == easy * emd_hunter.AIO_CTR_FACTOR


def test_rpm_is_clamped_around_cpc():
    assert ad_rpm(0.0) == emd_hunter.RPM_FLOOR_USD
    assert ad_rpm(100.0) == emd_hunter.RPM_CEIL_USD
    assert ad_rpm(1.0) == 12.0


def test_projection_ramps_and_starts_with_setup_cost():
    rows = project_months(
        volume=1000,
        ctr=0.1,
        rpm=12,
        horizon=12,
        domain_annual_usd=12,
        maintenance_monthly_usd=0,
        setup_cost_usd=400,
        monthly_rate=0.008,
        ramp_months=6,
        affiliate_epc_usd=0,
        affiliate_ctr=0,
    )
    assert len(rows) == 12
    assert rows[0]["clicks"] < rows[6]["clicks"]
    assert rows[0]["cumulative_net_usd"] < 0
    assert rows[-1]["cumulative_net_usd"] > rows[0]["cumulative_net_usd"]


def test_ev_is_probability_weighted_and_bracketed():
    base = evaluate(volume=20000, cpc=3.0, kd=15, vuln_score=80, has_aio=False, domain_annual_usd=11)
    low = evaluate(
        volume=20000, cpc=3.0, kd=15, vuln_score=80, has_aio=False, domain_annual_usd=11, ctr_scale=0.6, rpm_scale=0.6
    )
    high = evaluate(
        volume=20000, cpc=3.0, kd=15, vuln_score=80, has_aio=False, domain_annual_usd=11, ctr_scale=1.3, rpm_scale=1.4
    )
    assert base["ev_usd"] > 0
    assert low["ev_usd"] < base["ev_usd"] < high["ev_usd"]
    assert base["npv_if_success_usd"] > base["ev_usd"]
    assert base["breakeven_month"] is not None


def test_weak_candidate_has_negative_ev():
    weak = evaluate(volume=100, cpc=0.05, kd=80, vuln_score=10, has_aio=True, domain_annual_usd=35)
    assert weak["ev_usd"] < 0


def test_qualifies_rejects_brands_long_slugs_and_non_utility():
    assert qualifies("iban checker", volume=500, kd=10, cpc=1, min_volume=300, max_kd=35, min_cpc=0.2)[0]
    assert not qualifies("shopify calculator", volume=5000, kd=10, cpc=1, min_volume=300, max_kd=35, min_cpc=0.2)[0]
    assert not qualifies(
        "json formatter online free", volume=5000, kd=10, cpc=1, min_volume=300, max_kd=35, min_cpc=0.2
    )[0]
    assert not qualifies("best mortgage rates", volume=5000, kd=10, cpc=1, min_volume=300, max_kd=35, min_cpc=0.2)[0]
    assert not qualifies(
        "international currency converter", volume=5000, kd=10, cpc=1, min_volume=300, max_kd=35, min_cpc=0.2
    )[0]


def test_slugify_strips_punctuation():
    assert slugify("csv to json converter") == "csvtojsonconverter"


def test_rdap_classifies_404_available_and_200_taken():
    assert rdap_status("x.com", opener=_http_error(404)) == "available"
    assert rdap_status("x.com", opener=_registered) == "taken"


def test_rdap_fails_closed_on_persistent_errors(monkeypatch):
    monkeypatch.setattr(emd_hunter.time, "sleep", lambda _s: None)
    assert rdap_status("x.com", opener=_http_error(503)) == "unknown"


def test_find_available_domain_walks_tlds_and_fails_closed(monkeypatch):
    monkeypatch.setattr(emd_hunter.time, "sleep", lambda _s: None)
    statuses = {".com": 200, ".org": 404}

    def opener(request, timeout=12.0):
        tld = "." + request.full_url.rsplit(".", 1)[-1]
        code = statuses[tld]
        if code == 200:
            return _Response()
        raise urllib.error.HTTPError(request.full_url, code, "err", {}, None)

    assert find_available_domain("ibanchecker", [".com", ".org"], opener=opener, pause=0) == (
        "ibanchecker.org",
        "available",
        ".org",
    )
    assert find_available_domain("ibanchecker", [".io"], opener=_http_error(500), pause=0)[1] == "unknown"


def test_missing_difficulty_is_rejected():
    assert not qualifies("json formatter", volume=900, kd=None, cpc=1, min_volume=300, max_kd=35, min_cpc=0.2)[0]


def test_cluster_key_collapses_state_and_pay_variants():
    from emd_hunter import cluster_key

    assert cluster_key("ny payroll calculator") == cluster_key("nys pay calculator")
    assert cluster_key("ny payroll calculator") == cluster_key("pay calculator ny")
    assert cluster_key("maryland wage calculator") != cluster_key("ny payroll calculator")
