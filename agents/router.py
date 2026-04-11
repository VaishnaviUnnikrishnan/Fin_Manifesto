"""
agents/router.py
────────────────────────────────────────────────────────────────
Intent classifier — routes queries to the correct agent:
  TEMPORAL  → single company, year range
  PEER      → multiple companies, comparison
  HYBRID    → multi-company + multi-year
  GENERAL   → fallback vector search
────────────────────────────────────────────────────────────────
"""

import re
import logging
from dataclasses import dataclass
from typing import Optional

log = logging.getLogger(__name__)

# ── All companies in the dataset ─────────────────────────────
KNOWN_COMPANIES = {
    # Tech / Software
    "APPLE", "AMAZON", "AMD", "INTEL", "ADOBE", "SALESFORCE",
    "ACTIVISIONBLIZZARD", "ACTIVISION", "BLOCK",
    # Consumer / Retail
    "COCACOLA", "PEPSICO", "GENERALMILLS", "MCDONALDS",
    "COSTCO", "BESTBUY", "WALMART", "FOOTLOCKER", "ULTABEAUTY",
    "EBAY",
    # Financial
    "JPMORGAN", "AMERICANEXPRESS", "AMERICANWATERWORKS",
    # Healthcare / Pharma
    "JOHNSON_JOHNSON", "CVSHEALTH", "PFIZER",
    # Industrial / Energy
    "3M", "AES", "BOEING", "CORNING", "AMCOR", "FEDEX", "PGE",
    # Entertainment / Hospitality
    "MGMRESORTS",
    # Real Estate
    "BOSTONPROPERTIES",
}

# ── Aliases — what users might type vs canonical name ─────────
COMPANY_ALIASES = {
    # Coca-Cola
    "coca cola":        "COCACOLA",
    "coca-cola":        "COCACOLA",
    "coke":             "COCACOLA",
    # PepsiCo
    "pepsi":            "PEPSICO",
    "pepsi co":         "PEPSICO",
    # American Express
    "american express": "AMERICANEXPRESS",
    "amex":             "AMERICANEXPRESS",
    # American Water Works
    "american water":   "AMERICANWATERWORKS",
    "american water works": "AMERICANWATERWORKS",
    # Johnson & Johnson
    "johnson and johnson": "JOHNSON_JOHNSON",
    "johnson & johnson":   "JOHNSON_JOHNSON",
    "j&j":              "JOHNSON_JOHNSON",
    # CVS
    "cvs":              "CVSHEALTH",
    "cvs health":       "CVSHEALTH",
    # General Mills
    "general mills":    "GENERALMILLS",
    # Best Buy
    "best buy":         "BESTBUY",
    # Boston Properties
    "boston properties": "BOSTONPROPERTIES",
    # Activision Blizzard
    "activision blizzard": "ACTIVISIONBLIZZARD",
    "activision":       "ACTIVISIONBLIZZARD",
    "blizzard":         "ACTIVISIONBLIZZARD",
    # McDonald's
    "mcdonald's":       "MCDONALDS",
    "mcdonalds":        "MCDONALDS",
    # MGM
    "mgm":              "MGMRESORTS",
    "mgm resorts":      "MGMRESORTS",
    # Ulta Beauty
    "ulta":             "ULTABEAUTY",
    "ulta beauty":      "ULTABEAUTY",
    # PG&E
    "pg&e":             "PGE",
    "pacific gas":      "PGE",
    # Salesforce
    "salesforce":       "SALESFORCE",
    # Walmart
    "walmart":          "WALMART",
    # Pfizer
    "pfizer":           "PFIZER",
    # FedEx
    "fedex":            "FEDEX",
}

# ── Peer groups — companies that compete / can be compared ────
# Used by graph_store.py to build COMPETES_WITH relationships
# and by the peer agent to suggest comparisons
PEER_GROUPS = [
    # Big Tech / Cloud / Software
    {"APPLE", "AMAZON", "AMD", "INTEL", "ADOBE", "SALESFORCE"},
    # Gaming / Digital Entertainment
    {"ACTIVISIONBLIZZARD", "BLOCK", "EBAY"},
    # Consumer Staples / Food & Beverage
    {"COCACOLA", "PEPSICO", "GENERALMILLS", "WALMART"},
    # Quick Service / Fast Food
    {"MCDONALDS"},
    # Retail
    {"BESTBUY", "COSTCO", "WALMART", "FOOTLOCKER", "ULTABEAUTY", "EBAY"},
    # Financial Services
    {"JPMORGAN", "AMERICANEXPRESS", "BLOCK"},
    # Utilities / Water
    {"AMERICANWATERWORKS", "AES", "PGE"},
    # Healthcare / Pharma
    {"JOHNSON_JOHNSON", "CVSHEALTH", "PFIZER"},
    # Industrial / Diversified
    {"3M", "CORNING", "AMCOR", "BOEING"},
    # Logistics
    {"FEDEX"},
    # Energy
    {"AES", "PGE"},
    # Hospitality / Entertainment
    {"MGMRESORTS"},
    # Real Estate
    {"BOSTONPROPERTIES"},
]

YEAR_PATTERN    = re.compile(r"\b(20\d{2})\b")
COMPARE_WORDS   = re.compile(
    r"\b(compare|versus|vs\.?|benchmark|relative to|against|peer|competitor)\b", re.I
)
TEMPORAL_WORDS  = re.compile(
    r"\b(trend|evolution|over time|from \d{4}|growth|change|shift|pivot|history|trajectory)\b", re.I
)


@dataclass
class QueryIntent:
    intent:    str          # TEMPORAL | PEER | HYBRID | GENERAL
    companies: list[str]
    year_from: Optional[int]
    year_to:   Optional[int]
    metric:    Optional[str]
    raw_query: str


def extract_companies(query: str) -> list[str]:
    found = []
    q_upper = query.upper()

    # check aliases first
    q_lower = query.lower()
    for alias, canonical in COMPANY_ALIASES.items():
        if alias in q_lower:
            if canonical not in found:
                found.append(canonical)

    # check known company names
    for company in KNOWN_COMPANIES:
        if company in q_upper and company not in found:
            found.append(company)

    return found


def extract_years(query: str) -> tuple[Optional[int], Optional[int]]:
    years = [int(y) for y in YEAR_PATTERN.findall(query)]
    if not years:
        return None, None
    return min(years), max(years)


def extract_metric(query: str) -> Optional[str]:
    metric_keywords = [
        "revenue", "operating margin", "r&d", "research and development",
        "net income", "eps", "earnings per share", "ebitda", "gross margin",
        "capex", "debt", "cash", "segment", "profit", "loss", "expense",
    ]
    q_lower = query.lower()
    for kw in metric_keywords:
        if kw in q_lower:
            return kw
    return None


def classify(query: str) -> QueryIntent:
    companies = extract_companies(query)
    year_from, year_to = extract_years(query)
    metric = extract_metric(query)

    is_peer     = bool(COMPARE_WORDS.search(query)) or len(companies) > 1
    is_temporal = bool(TEMPORAL_WORDS.search(query)) or (
        year_from is not None and year_from != year_to
    )

    if is_peer and is_temporal:
        intent = "HYBRID"
    elif is_peer:
        intent = "PEER"
    elif is_temporal or (year_from and year_to):
        intent = "TEMPORAL"
    else:
        intent = "GENERAL"

    log.info("Intent: %s | Companies: %s | Years: %s–%s | Metric: %s",
             intent, companies, year_from, year_to, metric)

    return QueryIntent(
        intent    = intent,
        companies = companies,
        year_from = year_from,
        year_to   = year_to,
        metric    = metric,
        raw_query = query,
    )
