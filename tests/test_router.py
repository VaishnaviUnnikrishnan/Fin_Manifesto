"""tests/test_router.py — unit tests for the query router."""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from agents.router import classify


def test_temporal_intent():
    result = classify("Trace Apple's revenue from 2018 to 2023")
    assert result.intent == "TEMPORAL"
    assert "APPLE" in result.companies
    assert result.year_from == 2018
    assert result.year_to == 2023


def test_peer_intent():
    result = classify("Compare Apple and Amazon R&D spending")
    assert result.intent in ("PEER", "HYBRID")
    assert "APPLE" in result.companies
    assert "AMAZON" in result.companies


def test_hybrid_intent():
    result = classify("Compare Apple vs Amazon revenue from 2019 to 2022")
    assert result.intent == "HYBRID"


def test_general_intent():
    result = classify("What is the definition of operating margin?")
    assert result.intent == "GENERAL"


def test_company_alias():
    result = classify("How did Coca-Cola perform in 2021?")
    assert "COCACOLA" in result.companies


def test_metric_extraction():
    result = classify("Trace 3M's operating margin from 2015 to 2022")
    assert result.metric is not None
    assert "margin" in result.metric.lower()


if __name__ == "__main__":
    test_temporal_intent()
    test_peer_intent()
    test_hybrid_intent()
    test_general_intent()
    test_company_alias()
    test_metric_extraction()
    print("All tests passed.")
