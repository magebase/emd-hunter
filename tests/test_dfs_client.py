"""Vendored DataForSEO client contract (the only external dependency of the hunter)."""

from __future__ import annotations

import pytest
from dfs_client import DataForSEOClient, _item_domain, estimate_serp_cost, resolve_credentials


def _client(envelope):
    return DataForSEOClient("login", "password", transport=lambda *args, **kwargs: envelope)


def test_labs_items_normalize_volume_cpc_and_difficulty():
    envelope = {
        "status_code": 20000,
        "tasks": [
            {
                "status_code": 20000,
                "result": [
                    {
                        "items": [
                            {
                                "keyword": "ny payroll calculator",
                                "keyword_info": {"search_volume": 33100, "cpc": 11.04},
                                "keyword_properties": {"keyword_difficulty": 0},
                            }
                        ]
                    }
                ],
            }
        ],
    }
    rows = _client(envelope).keyword_ideas(["ny payroll calculator"], limit=10)
    assert rows == [
        {
            "keyword": "ny payroll calculator",
            "volume": 33100.0,
            "difficulty": 0,
            "cpc": 11.04,
            "monthly_searches": [],
            "serp_items": [],
        }
    ]


def test_failed_task_is_an_error_not_empty_data():
    envelope = {
        "status_code": 20000,
        "tasks": [{"status_code": 40501, "status_message": "Invalid Field: 'keyword'."}],
    }
    with pytest.raises(RuntimeError, match="40501"):
        _client(envelope).keyword_ideas(["x"], limit=10)


def test_item_domain_resolves_google_redirects_from_breadcrumb():
    assert _item_domain({"domain": "reddit.com"}) == "reddit.com"
    assert _item_domain({"domain": "google.com", "breadcrumb": "https://www.reddit.com › r/finance"}) == "reddit.com"
    assert _item_domain({"domain": "google.com", "url": "https://google.com/goto?url=x"}) == ""


def test_serp_cost_is_three_x_cheaper_in_queue_mode():
    assert estimate_serp_cost(1000, "queue") == pytest.approx(0.60)
    assert estimate_serp_cost(1000, "live") == pytest.approx(2.00)


def test_bulk_authority_endpoints_normalize_targets():
    envelope = {
        "status_code": 20000,
        "tasks": [
            {
                "status_code": 20000,
                "result": [{"items": [{"target": "Adp.com", "rank": 664}]}],
            }
        ],
    }
    assert _client(envelope).bulk_ranks(["adp.com"]) == {"adp.com": 664.0}

    spam = {
        "status_code": 20000,
        "tasks": [{"status_code": 20000, "result": [{"items": [{"target": "adp.com", "spam_score": 4}]}]}],
    }
    assert _client(spam).bulk_spam_score(["adp.com"]) == {"adp.com": 4.0}


def test_explicit_credentials_win():
    assert resolve_credentials("a@example.com", "secret") == ("a@example.com", "secret")


def test_clickstream_volumes_reads_real_query_demand():
    envelope = {
        "status_code": 20000,
        "tasks": [
            {
                "status_code": 20000,
                "result": [
                    {"items": [{"keyword": "Square Footage Converter", "search_volume": 183}]},
                ],
            }
        ],
    }
    assert _client(envelope).clickstream_volumes(["square footage converter"]) == {"square footage converter": 183.0}


def test_tokenize_collapses_hyphenated_form_ids():
    from dfs_client import tokenize

    assert "i94" in tokenize("I-94 Form")
    assert tokenize("I-94") == tokenize("i94")


def test_keywords_for_site_normalizes_operator_queries():
    envelope = {
        "status_code": 20000,
        "tasks": [
            {
                "status_code": 20000,
                "result": [
                    {"items": [{"keyword": "lien waiver form", "keyword_info": {"search_volume": 2400, "cpc": 1.4}}]}
                ],
            }
        ],
    }
    rows = _client(envelope).keywords_for_site("eforms.com", min_volume=100)
    assert rows[0]["keyword"] == "lien waiver form"
    assert rows[0]["volume"] == 2400
    assert rows[0]["cpc"] == 1.4


def test_maps_local_pack_normalizes_businesses():
    envelope = {
        "status_code": 20000,
        "tasks": [
            {
                "status_code": 20000,
                "result": [
                    {
                        "items": [
                            {
                                "type": "maps_search",
                                "rank_group": 1,
                                "title": "Express Septic",
                                "url": "https://septicsystempumping.com/",
                                "domain": "septicsystempumping.com",
                                "rating": {"value": 4.9, "votes_count": 552},
                                "place_id": "abc",
                            },
                            {"type": "maps_paid_item", "rank_group": 0, "title": "Ad"},
                        ]
                    }
                ],
            }
        ],
    }
    rows = _client(envelope).maps_local_pack("septic pumping boise")
    assert rows == [
        {
            "rank": 1,
            "title": "Express Septic",
            "url": "https://septicsystempumping.com/",
            "domain": "septicsystempumping.com",
            "rating": 4.9,
            "votes": 552,
            "place_id": "abc",
        }
    ]
