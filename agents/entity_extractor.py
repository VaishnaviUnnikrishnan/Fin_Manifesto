"""
agents/entity_extractor.py
────────────────────────────────────────────────────────────────
Dynamic entity extraction using the LLM + graph introspection.
NO hardcoded metric maps. The system discovers what exists in
the graph and uses the LLM to match query intent to graph entities.
────────────────────────────────────────────────────────────────
"""

import json
import logging
from typing import Optional
from neo4j import Driver
from agents.groq_client import get_client
from config import GROQ_MODEL

log = logging.getLogger(__name__)


def get_available_metrics(driver: Driver, companies: list[str]) -> list[str]:
    """
    Dynamically discover all metric names that exist in the graph
    for the given companies. No hardcoding — reads from Neo4j directly.
    """
    with driver.session() as s:
        result = s.run("""
            MATCH (c:Company)-[:HAS_METRIC]->(m:Metric)
            WHERE c.name IN $companies
            RETURN DISTINCT m.name AS metric_name
            ORDER BY m.name
        """, companies=[c.upper() for c in companies])
        return [r["metric_name"] for r in result]


def llm_extract_entities(
    query:             str,
    available_metrics: list[str],
    available_companies: list[str],
) -> dict:
    """
    Use the LLM to dynamically extract:
    - Which metric(s) from the graph are most relevant to the query
    - Which companies are mentioned or implied
    - Year range
    - Query type

    Returns structured JSON — no hardcoded rules.
    """
    client = get_client()

    prompt = f"""You are a financial graph query analyzer. Your job is to map a natural language
query to entities that exist in a knowledge graph.

AVAILABLE METRIC NAMES IN THE GRAPH:
{json.dumps(available_metrics, indent=2)}

AVAILABLE COMPANIES IN THE GRAPH:
{json.dumps(available_companies, indent=2)}

USER QUERY: "{query}"

Analyze the query and return ONLY a JSON object with these fields:
{{
  "matched_metrics": ["list of metric names from AVAILABLE METRICS that best match what the user is asking about"],
  "matched_companies": ["list of company names from AVAILABLE COMPANIES mentioned or implied"],
  "year_from": <integer year or null>,
  "year_to": <integer year or null>,
  "query_type": "TEMPORAL | PEER | HYBRID | GENERAL",
  "reasoning": "one sentence explaining your metric selection"
}}

Rules:
- matched_metrics must ONLY contain names from the AVAILABLE METRICS list above
- matched_companies must ONLY contain names from the AVAILABLE COMPANIES list above
- If the user asks about "revenue" match it to "revenue" if it exists, or the closest available metric
- If the user asks about "margin" or "profitability", match to operating_income or net_income
- If no metric clearly matches, return an empty list
- Return ONLY the JSON object, no other text"""

    try:
        response = client.chat.completions.create(
            model       = GROQ_MODEL,
            messages    = [{"role": "user", "content": prompt}],
            max_tokens  = 500,
            temperature = 0.0,
        )
        raw = response.choices[0].message.content.strip()
        # strip markdown code blocks if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw.strip())
    except Exception as e:
        log.error("LLM entity extraction failed: %s", e)
        return {
            "matched_metrics":   [],
            "matched_companies": [],
            "year_from":         None,
            "year_to":           None,
            "query_type":        "GENERAL",
            "reasoning":         "fallback due to extraction error",
        }


def get_available_companies(driver: Driver) -> list[str]:
    """Get all company names that exist in the graph."""
    with driver.session() as s:
        result = s.run("MATCH (c:Company) RETURN c.name AS name ORDER BY c.name")
        return [r["name"] for r in result]
