"""
api/routes.py
────────────────────────────────────────────────────────────────
FastAPI routes:
  POST /query          → run a Graph RAG query
  POST /ingest         → trigger indexing pipeline
  GET  /graph/summary  → node/edge counts
  GET  /graph/company  → company subgraph data
  GET  /graph/temporal → temporal metric data
  GET  /graph/peers    → peer metric comparison
  GET  /visualize/full → generate full graph HTML
  GET  /visualize/company → company subgraph HTML
────────────────────────────────────────────────────────────────
"""

import logging
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agents.graph_rag_agent import run_query, AgentResponse
from indexing.graph_store import (
    get_driver, get_graph_summary,
    get_temporal_metrics, get_peer_metrics,
    get_segments, get_peers,
)
from visualization.graph_viz import (
    visualize_full_graph,
    visualize_company_subgraph,
)

log    = logging.getLogger(__name__)
router = APIRouter()


# ── Request / Response models ─────────────────────────────────
class QueryRequest(BaseModel):
    query:     str
    company:   Optional[str]  = None
    year_from: Optional[int]  = None
    year_to:   Optional[int]  = None


class QueryResponse(BaseModel):
    answer:        str
    intent:        str
    companies:     list[str]
    year_from:     Optional[int]
    year_to:       Optional[int]
    sources:       list[dict]
    graph_metrics: list[dict]


# ── Query endpoint ────────────────────────────────────────────
@router.post("/query", response_model=QueryResponse)
async def query_endpoint(req: QueryRequest):
    try:
        result: AgentResponse = run_query(req.query)
        return QueryResponse(
            answer        = result.answer,
            intent        = result.intent,
            companies     = result.companies,
            year_from     = result.year_from,
            year_to       = result.year_to,
            sources       = result.sources[:5],  # top 5 for API response
            graph_metrics = result.graph_metrics,
        )
    except Exception as e:
        log.error("Query failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


# ── Graph summary ─────────────────────────────────────────────
@router.get("/graph/summary")
async def graph_summary():
    try:
        driver  = get_driver()
        summary = get_graph_summary(driver)
        driver.close()
        return summary
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Temporal metrics ──────────────────────────────────────────
@router.get("/graph/temporal")
async def temporal_metrics(
    company:   str,
    metric:    str,
    year_from: int = 2015,
    year_to:   int = 2023,
):
    try:
        driver  = get_driver()
        data    = get_temporal_metrics(driver, company, metric, year_from, year_to)
        driver.close()
        return {"company": company, "metric": metric, "data": data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Peer metrics ──────────────────────────────────────────────
@router.get("/graph/peers")
async def peer_metrics(
    companies:  str,           # comma-separated
    metric:     str,
    year_from:  Optional[int] = None,
    year_to:    Optional[int] = None,
):
    try:
        company_list = [c.strip().upper() for c in companies.split(",")]
        driver       = get_driver()
        data         = get_peer_metrics(driver, company_list, metric, year_from, year_to)
        driver.close()
        return {"companies": company_list, "metric": metric, "data": data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Segments ──────────────────────────────────────────────────
@router.get("/graph/segments")
async def segments(company: str, year: Optional[int] = None):
    try:
        driver = get_driver()
        data   = get_segments(driver, company, year)
        driver.close()
        return {"company": company, "segments": data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Peer list ─────────────────────────────────────────────────
@router.get("/graph/company/peers")
async def company_peers(company: str):
    try:
        driver = get_driver()
        peers  = get_peers(driver, company)
        driver.close()
        return {"company": company, "peers": peers}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Visualize full graph ──────────────────────────────────────
@router.get("/visualize/full")
async def viz_full(limit: int = 300):
    try:
        path = visualize_full_graph(limit=limit)
        return {"status": "ok", "file": path,
                "message": f"Open {path} in your browser"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Visualize company subgraph ────────────────────────────────
@router.get("/visualize/company")
async def viz_company(company: str):
    try:
        path = visualize_company_subgraph(company)
        return {"status": "ok", "file": path,
                "message": f"Open {path} in your browser"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
