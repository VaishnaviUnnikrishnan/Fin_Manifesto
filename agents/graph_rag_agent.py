"""
agents/graph_rag_agent.py
────────────────────────────────────────────────────────────────
Main Graph RAG agent.
Orchestrates: router → retrieval → context build → LLM generate
────────────────────────────────────────────────────────────────
"""

import logging
from dataclasses import dataclass
from typing import Optional

from agents.router import classify, QueryIntent
from agents.groq_client import generate
from indexing.qdrant_store import search, search_temporal, search_peer
from indexing.graph_store import (
    get_driver,
    get_temporal_metrics,
    get_peer_metrics,
    get_segments,
    get_peers,
    get_management_tone,
    get_all_metrics_for_company,
    get_dynamic_relationships,
    get_dynamic_metrics,
    discover_available_metrics,
)
from retrieval.context_builder import (
    build_temporal_context,
    build_peer_context,
    build_generic_context,
)
from visualization.nx_graph import visualize_query, print_graph_stats, build_query_subgraph

log = logging.getLogger(__name__)


@dataclass
class AgentResponse:
    answer:        str
    intent:        str
    companies:     list[str]
    year_from:     Optional[int]
    year_to:       Optional[int]
    sources:       list[dict]
    graph_metrics: list[dict]
    context:       str


def run_query(query: str) -> AgentResponse:
    intent: QueryIntent = classify(query)
    driver = get_driver()

    try:
        if intent.intent == "TEMPORAL":
            result = _temporal_query(query, intent, driver)
        elif intent.intent == "PEER":
            result = _peer_query(query, intent, driver)
        elif intent.intent == "HYBRID":
            result = _hybrid_query(query, intent, driver)
        else:
            result = _general_query(query, intent, driver)

        # ── visualize query subgraph after every query ────────
        try:
            G = build_query_subgraph(
                driver    = driver,
                companies = result.companies or ["UNKNOWN"],
                year_from = result.year_from,
                year_to   = result.year_to,
                metric    = intent.metric,
            )
            print_graph_stats(G)
            from visualization.nx_graph import render_query_graph
            render_query_graph(
                G           = G,
                companies   = result.companies or ["UNKNOWN"],
                query       = query,
                output_path = "visualization/query_graph.html",
                auto_open   = True,
            )
        except Exception as viz_err:
            log.warning("Graph visualization failed: %s", viz_err)

        return result

    finally:
        driver.close()


# ── TEMPORAL ─────────────────────────────────────────────────
def _temporal_query(query: str, intent: QueryIntent, driver) -> AgentResponse:
    company   = intent.companies[0] if intent.companies else "UNKNOWN"
    year_from = intent.year_from or 2015
    year_to   = intent.year_to   or 2023

    # ── discover what metrics actually exist — no hardcoding ──
    available = discover_available_metrics(driver, company)
    log.info("Available metrics for %s: %s", company, available[:10])

    # ── find best matching metric from what the graph has ─────
    graph_metrics = []
    matched_metric = intent.metric

    if intent.metric:
        # try structured metrics first
        graph_metrics = get_temporal_metrics(
            driver, company, intent.metric, year_from, year_to
        )

        # if nothing found, try dynamic metrics from CrewAI extraction
        if not graph_metrics:
            graph_metrics = get_dynamic_metrics(
                driver, company, intent.metric, year_from, year_to
            )

        # if still nothing, find closest match from available metrics
        if not graph_metrics and available:
            query_words = set(intent.metric.lower().replace("_", " ").split())
            best_match  = None
            best_score  = 0
            for avail in available:
                avail_words = set(avail.lower().replace("_", " ").split())
                score = len(query_words & avail_words)
                if score > best_score:
                    best_score  = score
                    best_match  = avail
            if best_match and best_score > 0:
                log.info("Fuzzy matched '%s' → '%s'", intent.metric, best_match)
                matched_metric = best_match
                graph_metrics  = get_temporal_metrics(
                    driver, company, best_match, year_from, year_to
                )

    # ── fall back to ALL metrics if still nothing ─────────────
    if not graph_metrics:
        graph_metrics = get_all_metrics_for_company(driver, company)
        graph_metrics = [
            m for m in graph_metrics
            if year_from <= int(m.get("year", 0)) <= year_to
        ]

    # ── dynamic relationships from CrewAI ─────────────────────
    dynamic_rels = get_dynamic_relationships(driver, company, year_from, year_to)

    # ── management tone — narrative shift detection ────────────
    tone_data = get_management_tone(driver, company, year_from, year_to)

    # ── segment breakdown ─────────────────────────────────────
    segments = get_segments(driver, company)

    # ── Qdrant semantic text retrieval ───────────────────────
    chunks = search_temporal(query, company, year_from, year_to, top_k=15)

    # ── build context ─────────────────────────────────────────
    context = build_temporal_context(
        chunks, graph_metrics, company, year_from, year_to, query
    )

    # append dynamic relationships from graph
    if dynamic_rels:
        context += "\n\n## Dynamic Relationships (extracted by AI agent)\n"
        context += "| Year | Source | Relationship | Target | Evidence |\n"
        context += "|------|--------|--------------|--------|----------|\n"
        for rel in dynamic_rels[:20]:
            context += (f"| {rel.get('year','')} | {rel.get('source','')[:30]} "
                        f"| {rel.get('relation','')} | {rel.get('target','')[:30]} "
                        f"| {rel.get('evidence','')[:60]} |\n")

    # append management tone
    if tone_data:
        context += "\n\n## Management Sentiment Trend\n"
        context += "| Year | Sentiment | Justification |\n"
        context += "|------|-----------|---------------|\n"
        for t in tone_data:
            context += f"| {t.get('year','')} | {t.get('sentiment','')} | {t.get('justification','')[:100]} |\n"

    # append segments
    if segments:
        context += "\n\n## Business Segments\n"
        context += "| Year | Segment | Revenue | % of Total |\n"
        context += "|------|---------|---------|------------|\n"
        for seg in segments:
            context += (f"| {seg.get('year','')} | {seg.get('segment','')} "
                        f"| {seg.get('revenue','')} | {seg.get('pct','')} |\n")

    answer = generate(context, query)

    return AgentResponse(
        answer        = answer,
        intent        = "TEMPORAL",
        companies     = [company],
        year_from     = year_from,
        year_to       = year_to,
        sources       = chunks,
        graph_metrics = graph_metrics,
        context       = context,
    )


# ── PEER ─────────────────────────────────────────────────────
def _peer_query(query: str, intent: QueryIntent, driver) -> AgentResponse:
    companies = intent.companies
    if not companies:
        companies = ["APPLE", "AMAZON"]  # fallback

    # expand with graph peers if only one company given
    if len(companies) == 1:
        peers = get_peers(driver, companies[0])
        if peers:
            companies = [companies[0]] + peers[:3]

    # graph retrieval
    graph_metrics = []
    if intent.metric:
        graph_metrics = get_peer_metrics(
            driver, companies, intent.metric,
            intent.year_from, intent.year_to
        )

    # vector retrieval
    chunks = search_peer(
        query, companies,
        year_from=intent.year_from,
        year_to=intent.year_to,
        top_k=20,
    )

    context = build_peer_context(
        chunks, graph_metrics, companies, query,
        intent.year_from, intent.year_to
    )
    answer = generate(context, query)

    return AgentResponse(
        answer        = answer,
        intent        = "PEER",
        companies     = companies,
        year_from     = intent.year_from,
        year_to       = intent.year_to,
        sources       = chunks,
        graph_metrics = graph_metrics,
        context       = context,
    )


# ── HYBRID ───────────────────────────────────────────────────
def _hybrid_query(query: str, intent: QueryIntent, driver) -> AgentResponse:
    companies = intent.companies or ["APPLE", "AMAZON"]
    year_from = intent.year_from or 2015
    year_to   = intent.year_to   or 2023

    # both graph retrievals
    graph_metrics = []
    if intent.metric:
        graph_metrics = get_peer_metrics(
            driver, companies, intent.metric, year_from, year_to
        )

    # segments for all companies
    all_segments = []
    for company in companies:
        segs = get_segments(driver, company)
        all_segments.extend(segs)

    # vector retrieval from all companies
    chunks = search_peer(query, companies, year_from, year_to, top_k=25)

    # deduplicate chunks
    seen   = set()
    unique = []
    for c in chunks:
        if c.get("chunk_id") not in seen:
            seen.add(c.get("chunk_id"))
            unique.append(c)

    context = build_peer_context(
        unique, graph_metrics, companies, query, year_from, year_to
    )
    if all_segments:
        context += "\n\n## Segment Evolution Across Companies\n"
        context += "| Company | Year | Segment | % of Total |\n"
        context += "|---------|------|---------|------------|\n"
        for seg in all_segments:
            context += (f"| {seg.get('company','')} | {seg.get('year','')} "
                        f"| {seg.get('segment','')} | {seg.get('pct','')} |\n")

    answer = generate(context, query)

    return AgentResponse(
        answer        = answer,
        intent        = "HYBRID",
        companies     = companies,
        year_from     = year_from,
        year_to       = year_to,
        sources       = unique,
        graph_metrics = graph_metrics,
        context       = context,
    )


# ── GENERAL ──────────────────────────────────────────────────
def _general_query(query: str, intent: QueryIntent, driver) -> AgentResponse:
    chunks  = search(query, top_k=10)
    context = build_generic_context(chunks, query)
    answer  = generate(context, query)

    return AgentResponse(
        answer        = answer,
        intent        = "GENERAL",
        companies     = intent.companies,
        year_from     = intent.year_from,
        year_to       = intent.year_to,
        sources       = chunks,
        graph_metrics = [],
        context       = context,
    )
