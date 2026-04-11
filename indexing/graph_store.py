"""
indexing/graph_store.py
────────────────────────────────────────────────────────────────
Neo4j knowledge graph store.

Node types:
  (:Company)   (:Filing)   (:Metric)
  (:Segment)   (:Event)    (:Chunk)

Key relationships:
  (Company)-[:FILED]->(Filing)
  (Company)-[:HAS_METRIC]->(Metric)
  (Company)-[:HAS_SEGMENT]->(Segment)
  (Filing)-[:CONTAINS]->(Metric)
  (Filing)-[:REPORTS]->(Segment)
  (Filing)-[:MENTIONS]->(Event)
  (Filing)-[:HAS_CHUNK]->(Chunk)
  (Metric)-[:SOURCED_FROM]->(Chunk)
  (Metric)-[:NEXT_PERIOD]->(Metric)   ← temporal chain
  (Company)-[:COMPETES_WITH]->(Company) ← peer relationships
────────────────────────────────────────────────────────────────
"""

import logging
from typing import Optional
from neo4j import GraphDatabase, Driver
from config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD
from ingestion.parser import ParsedDocument

log = logging.getLogger(__name__)

# companies that compete with each other (industry groupings)
PEER_GROUPS = [
    {"APPLE", "AMAZON", "AMD", "INTEL", "ADOBE", "SALESFORCE"},
    {"ACTIVISIONBLIZZARD", "BLOCK", "EBAY"},
    {"COCACOLA", "PEPSICO", "GENERALMILLS", "WALMART"},
    {"MCDONALDS"},
    {"BESTBUY", "COSTCO", "WALMART", "FOOTLOCKER", "ULTABEAUTY", "EBAY"},
    {"JPMORGAN", "AMERICANEXPRESS", "BLOCK"},
    {"AMERICANWATERWORKS", "AES", "PGE"},
    {"JOHNSON_JOHNSON", "CVSHEALTH", "PFIZER"},
    {"3M", "CORNING", "AMCOR", "BOEING"},
    {"FEDEX"},
    {"AES", "PGE"},
    {"MGMRESORTS"},
    {"BOSTONPROPERTIES"},
]


def get_driver() -> Driver:
    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))


def create_constraints(driver: Driver) -> None:
    with driver.session() as s:
        queries = [
            "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Company)  REQUIRE c.name IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (f:Filing)   REQUIRE f.doc_id IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (m:Metric)   REQUIRE m.metric_id IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (seg:Segment) REQUIRE seg.segment_id IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (ch:Chunk)   REQUIRE ch.chunk_id IS UNIQUE",
        ]
        for q in queries:
            s.run(q)
    log.info("Neo4j constraints created.")


def ingest_document(driver: Driver, doc: ParsedDocument) -> None:
    with driver.session() as s:
        # ── Company node ──────────────────────────────────────
        s.run("""
            MERGE (c:Company {name: $company})
            SET c.name = $company
        """, company=doc.company)

        # ── Filing node ───────────────────────────────────────
        s.run("""
            MERGE (f:Filing {doc_id: $doc_id})
            SET f.company   = $company,
                f.year      = $year,
                f.quarter   = $quarter,
                f.form      = $form
        """, doc_id=doc.doc_id, company=doc.company,
             year=doc.year, quarter=doc.quarter or "", form=doc.form)

        # Company → Filing
        s.run("""
            MATCH (c:Company {name: $company})
            MATCH (f:Filing  {doc_id: $doc_id})
            MERGE (c)-[:FILED]->(f)
        """, company=doc.company, doc_id=doc.doc_id)

        # ── Metric nodes ──────────────────────────────────────
        for i, metric in enumerate(doc.metrics):
            metric_id = f"{doc.doc_id}_metric_{i}"
            s.run("""
                MERGE (m:Metric {metric_id: $metric_id})
                SET m.name    = $name,
                    m.value   = $value,
                    m.unit    = $unit,
                    m.year    = $year,
                    m.quarter = $quarter,
                    m.company = $company
            """, metric_id=metric_id,
                 name=metric["name"],
                 value=str(metric["value"]),
                 unit=metric.get("unit", "UNKNOWN"),
                 year=doc.year,
                 quarter=doc.quarter or "",
                 company=doc.company)

            # Company → Metric
            s.run("""
                MATCH (c:Company {name: $company})
                MATCH (m:Metric  {metric_id: $metric_id})
                MERGE (c)-[:HAS_METRIC {year: $year}]->(m)
            """, company=doc.company, metric_id=metric_id, year=doc.year)

            # Filing → Metric
            s.run("""
                MATCH (f:Filing {doc_id: $doc_id})
                MATCH (m:Metric {metric_id: $metric_id})
                MERGE (f)-[:CONTAINS]->(m)
            """, doc_id=doc.doc_id, metric_id=metric_id)

        # ── Segment nodes ─────────────────────────────────────
        for i, seg in enumerate(doc.segments):
            seg_id = f"{doc.doc_id}_seg_{i}"
            s.run("""
                MERGE (seg:Segment {segment_id: $seg_id})
                SET seg.name        = $name,
                    seg.revenue     = $revenue,
                    seg.year        = $year,
                    seg.quarter     = $quarter,
                    seg.pct_of_total= $pct,
                    seg.company     = $company
            """, seg_id=seg_id,
                 name=seg.get("name", "Unknown"),
                 revenue=str(seg.get("revenue", "")),
                 year=doc.year,
                 quarter=doc.quarter or "",
                 pct=str(seg.get("pct_of_total", "")),
                 company=doc.company)

            s.run("""
                MATCH (c:Company {name: $company})
                MATCH (seg:Segment {segment_id: $seg_id})
                MERGE (c)-[:HAS_SEGMENT {year: $year}]->(seg)
            """, company=doc.company, seg_id=seg_id, year=doc.year)

            s.run("""
                MATCH (f:Filing {doc_id: $doc_id})
                MATCH (seg:Segment {segment_id: $seg_id})
                MERGE (f)-[:REPORTS]->(seg)
            """, doc_id=doc.doc_id, seg_id=seg_id)

        # ── Event nodes ───────────────────────────────────────
        for i, ev in enumerate(doc.events):
            ev_id = f"{doc.doc_id}_ev_{i}"
            s.run("""
                MERGE (e:Event {event_id: $ev_id})
                SET e.type        = $ev_type,
                    e.description = $desc,
                    e.year        = $year,
                    e.quarter     = $quarter,
                    e.sentiment   = $sentiment,
                    e.company     = $company
            """, ev_id=ev_id,
                 ev_type=ev.get("type", "General"),
                 desc=ev.get("description", ""),
                 year=doc.year,
                 quarter=doc.quarter or "",
                 sentiment=ev.get("sentiment", "neutral"),
                 company=doc.company)

            s.run("""
                MATCH (f:Filing {doc_id: $doc_id})
                MATCH (e:Event  {event_id: $ev_id})
                MERGE (f)-[:MENTIONS]->(e)
            """, doc_id=doc.doc_id, ev_id=ev_id)

        # ── Chunk nodes (top 20 per doc to keep graph lean) ───
        for chunk in doc.chunks[:20]:
            s.run("""
                MERGE (ch:Chunk {chunk_id: $chunk_id})
                SET ch.text    = $text,
                    ch.section = $section,
                    ch.page    = $page,
                    ch.company = $company,
                    ch.year    = $year
            """, chunk_id=chunk.chunk_id,
                 text=chunk.text[:500],
                 section=chunk.section,
                 page=chunk.page,
                 company=doc.company,
                 year=doc.year)

            s.run("""
                MATCH (f:Filing {doc_id: $doc_id})
                MATCH (ch:Chunk {chunk_id: $chunk_id})
                MERGE (f)-[:HAS_CHUNK]->(ch)
            """, doc_id=doc.doc_id, chunk_id=chunk.chunk_id)

    log.info("Ingested %s → metrics=%d segments=%d events=%d chunks=%d",
             doc.doc_id, len(doc.metrics), len(doc.segments),
             len(doc.events), min(len(doc.chunks), 20))


def build_temporal_chains(driver: Driver) -> None:
    """Link Metric nodes chronologically with NEXT_PERIOD relationships."""
    with driver.session() as s:
        s.run("""
            MATCH (m1:Metric), (m2:Metric)
            WHERE m1.company = m2.company
              AND m1.name    = m2.name
              AND m1.year + 1 = m2.year
              AND m1.quarter  = m2.quarter
            MERGE (m1)-[:NEXT_PERIOD]->(m2)
        """)
    log.info("Temporal chains built (NEXT_PERIOD relationships).")


def build_peer_relationships(driver: Driver) -> None:
    """Link companies in the same industry with COMPETES_WITH."""
    with driver.session() as s:
        for group in PEER_GROUPS:
            companies = list(group)
            for i in range(len(companies)):
                for j in range(i + 1, len(companies)):
                    s.run("""
                        MATCH (a:Company {name: $c1})
                        MATCH (b:Company {name: $c2})
                        MERGE (a)-[:COMPETES_WITH]->(b)
                        MERGE (b)-[:COMPETES_WITH]->(a)
                    """, c1=companies[i], c2=companies[j])
    log.info("Peer relationships built (COMPETES_WITH).")


# ── Graph Query Functions ─────────────────────────────────────

def get_temporal_metrics(
    driver:    Driver,
    company:   str,
    metric:    str,
    year_from: int,
    year_to:   int,
) -> list[dict]:
    """
    Traverse year chain for a metric.
    Matches both exact name and partial — e.g. 'operating margin'
    matches 'operating_income' and 'operating_margin'.
    """
    # normalise search term — "operating margin" → "operating"
    search_term = metric.lower().replace(" ", "_").replace("&", "").strip()

    with driver.session() as s:
        result = s.run("""
            MATCH (c:Company {name: $company})-[:HAS_METRIC]->(m:Metric)
            WHERE toLower(m.name) CONTAINS $metric
              AND m.year >= $year_from
              AND m.year <= $year_to
            RETURN m.name AS metric, m.value AS value,
                   m.unit AS unit, m.year AS year,
                   m.quarter AS quarter
            ORDER BY m.year ASC
        """, company=company.upper(),
             metric=search_term,
             year_from=year_from,
             year_to=year_to)
        return [dict(r) for r in result]


def get_peer_metrics(
    driver:    Driver,
    companies: list[str],
    metric:    str,
    year_from: Optional[int] = None,
    year_to:   Optional[int] = None,
) -> list[dict]:
    """Compare a metric across multiple companies."""
    search_term = metric.lower().replace(" ", "_").replace("&", "").strip()
    with driver.session() as s:
        result = s.run("""
            MATCH (c:Company)-[:HAS_METRIC]->(m:Metric)
            WHERE c.name IN $companies
              AND toLower(m.name) CONTAINS $metric
              AND ($year_from IS NULL OR m.year >= $year_from)
              AND ($year_to   IS NULL OR m.year <= $year_to)
            RETURN c.name AS company, m.name AS metric,
                   m.value AS value, m.unit AS unit,
                   m.year AS year
            ORDER BY c.name, m.year
        """, companies=[c.upper() for c in companies],
             metric=search_term,
             year_from=year_from, year_to=year_to)
        return [dict(r) for r in result]


def get_segments(
    driver:  Driver,
    company: str,
    year:    Optional[int] = None,
) -> list[dict]:
    """Get business segment breakdown for pivot detection."""
    with driver.session() as s:
        result = s.run("""
            MATCH (c:Company {name: $company})-[:HAS_SEGMENT]->(seg:Segment)
            WHERE ($year IS NULL OR seg.year = $year)
            RETURN seg.name AS segment, seg.revenue AS revenue,
                   seg.pct_of_total AS pct, seg.year AS year
            ORDER BY seg.year, seg.pct_of_total DESC
        """, company=company.upper(), year=year)
        return [dict(r) for r in result]


def get_peers(driver: Driver, company: str) -> list[str]:
    """Get all peer companies."""
    with driver.session() as s:
        result = s.run("""
            MATCH (c:Company {name: $company})-[:COMPETES_WITH]->(peer:Company)
            RETURN peer.name AS peer
        """, company=company.upper())
        return [r["peer"] for r in result]


def get_management_tone(
    driver:  Driver,
    company: str,
    year_from: Optional[int] = None,
    year_to:   Optional[int] = None,
) -> list[dict]:
    """Get management sentiment trend across years — narrative shift detection."""
    with driver.session() as s:
        result = s.run("""
            MATCH (c:Company {name: $company})-[:FILED]->(f:Filing)-[:MENTIONS]->(e:Event)
            WHERE e.type = 'management_tone'
              AND ($year_from IS NULL OR f.year >= $year_from)
              AND ($year_to   IS NULL OR f.year <= $year_to)
            RETURN f.year AS year, e.sentiment AS sentiment,
                   e.description AS justification
            ORDER BY f.year ASC
        """, company=company.upper(),
             year_from=year_from, year_to=year_to)
        return [dict(r) for r in result]


def get_all_metrics_for_company(
    driver:  Driver,
    company: str,
    year:    Optional[int] = None,
) -> list[dict]:
    """Get all available metrics for a company — useful for discovery."""
    with driver.session() as s:
        result = s.run("""
            MATCH (c:Company {name: $company})-[:HAS_METRIC]->(m:Metric)
            WHERE ($year IS NULL OR m.year = $year)
            RETURN m.name AS metric, m.value AS value,
                   m.unit AS unit, m.year AS year
            ORDER BY m.year, m.name
        """, company=company.upper(), year=year)
        return [dict(r) for r in result]


def get_graph_summary(driver: Driver) -> dict:
    """Return node and relationship counts for the graph."""
    with driver.session() as s:
        counts = {}
        for label in ["Company", "Filing", "Metric", "Segment",
                       "Event", "Chunk", "DynamicMetric", "Concept"]:
            try:
                result = s.run(f"MATCH (n:{label}) RETURN count(n) AS cnt")
                counts[label] = result.single()["cnt"]
            except Exception:
                counts[label] = 0
        rel_result = s.run("MATCH ()-[r]->() RETURN count(r) AS cnt")
        counts["Relationships"] = rel_result.single()["cnt"]
        return counts


def store_dynamic_relationships(
    driver: Driver,
    result,
    company: str,
    doc_id:  str,
) -> None:
    """Store CrewAI-extracted entities and relationships in Neo4j."""
    with driver.session() as s:

        # store extracted entities as DynamicMetric nodes
        for i, entity in enumerate(result.entities):
            node_id = f"{doc_id}_dyn_{i}"
            s.run("""
                MERGE (dm:DynamicMetric {metric_id: $mid})
                SET dm.name    = $name,
                    dm.value   = $value,
                    dm.unit    = $unit,
                    dm.year    = $year,
                    dm.company = $company,
                    dm.context = $context,
                    dm.doc_id  = $doc_id
            """, mid=node_id,
                 name=entity.name,
                 value=str(entity.value or ""),
                 unit=entity.unit or "UNKNOWN",
                 year=entity.year or 0,
                 company=company.upper(),
                 context=entity.context,
                 doc_id=doc_id)

            s.run("""
                MATCH (c:Company {name: $company})
                MATCH (dm:DynamicMetric {metric_id: $mid})
                MERGE (c)-[:HAS_DYNAMIC_METRIC]->(dm)
            """, company=company.upper(), mid=node_id)

        # store relationships as typed Concept edges
        for rel in result.relationships:
            if rel.confidence < 0.5:
                continue
            rel_type = rel.relation.replace(" ", "_").upper()
            s.run("""
                MERGE (src:Concept {name: $src, company: $company})
                SET src.year = $year
            """, src=rel.source[:100], company=company.upper(), year=rel.year or 0)
            s.run("""
                MERGE (tgt:Concept {name: $tgt, company: $company})
                SET tgt.year = $year
            """, tgt=rel.target[:100], company=company.upper(), year=rel.year or 0)
            try:
                s.run(f"""
                    MATCH (src:Concept {{name: $src, company: $company}})
                    MATCH (tgt:Concept {{name: $tgt, company: $company}})
                    MERGE (src)-[r:{rel_type} {{year: $year, doc_id: $doc_id}}]->(tgt)
                    SET r.confidence = $conf, r.evidence = $evidence
                """, src=rel.source[:100], tgt=rel.target[:100],
                     company=company.upper(), year=rel.year or 0,
                     doc_id=doc_id, conf=rel.confidence,
                     evidence=rel.evidence[:300])
            except Exception as e:
                log.debug("Relationship store error: %s", e)

    log.info("  DYN  %-50s  entities=%d  rels=%d",
             doc_id, len(result.entities), len(result.relationships))


def get_dynamic_relationships(
    driver:    Driver,
    company:   str,
    year_from: Optional[int] = None,
    year_to:   Optional[int] = None,
) -> list[dict]:
    """Get all dynamic relationships for a company — traversed at query time."""
    with driver.session() as s:
        result = s.run("""
            MATCH (src:Concept {company: $company})-[r]->(tgt:Concept {company: $company})
            WHERE ($year_from IS NULL OR r.year >= $year_from)
              AND ($year_to   IS NULL OR r.year <= $year_to)
            RETURN src.name AS source, type(r) AS relation,
                   tgt.name AS target, r.year AS year,
                   r.confidence AS confidence, r.evidence AS evidence
            ORDER BY r.year, r.confidence DESC
        """, company=company.upper(),
             year_from=year_from, year_to=year_to)
        return [dict(r) for r in result]


def get_dynamic_metrics(
    driver:    Driver,
    company:   str,
    metric:    str,
    year_from: Optional[int] = None,
    year_to:   Optional[int] = None,
) -> list[dict]:
    """
    Find metrics dynamically by name similarity on DynamicMetric nodes.
    No hardcoded aliases — the graph tells us what exists.
    """
    with driver.session() as s:
        result = s.run("""
            MATCH (c:Company {name: $company})-[:HAS_DYNAMIC_METRIC]->(dm:DynamicMetric)
            WHERE toLower(dm.name) CONTAINS toLower($metric)
              AND ($year_from IS NULL OR dm.year >= $year_from)
              AND ($year_to   IS NULL OR dm.year <= $year_to)
            RETURN dm.name AS metric, dm.value AS value,
                   dm.unit AS unit, dm.year AS year,
                   dm.context AS context
            ORDER BY dm.year ASC
        """, company=company.upper(), metric=metric,
             year_from=year_from, year_to=year_to)
        return [dict(r) for r in result]


def discover_available_metrics(driver: Driver, company: str) -> list[str]:
    """
    Discover what metrics exist for a company — no hardcoding.
    Query agent uses this to know what to search for.
    """
    with driver.session() as s:
        struct = s.run("""
            MATCH (c:Company {name: $company})-[:HAS_METRIC]->(m:Metric)
            RETURN DISTINCT m.name AS name ORDER BY m.name
        """, company=company.upper())
        dynamic = s.run("""
            MATCH (c:Company {name: $company})-[:HAS_DYNAMIC_METRIC]->(dm:DynamicMetric)
            RETURN DISTINCT dm.name AS name ORDER BY dm.name
        """, company=company.upper())
    return list(set([r["name"] for r in struct] + [r["name"] for r in dynamic]))


def get_full_graph_data(driver: Driver, limit: int = 500) -> dict:
    """Export nodes and edges for NetworkX visualization."""
    with driver.session() as s:
        nodes_result = s.run("""
            MATCH (n)
            RETURN id(n) AS id, labels(n) AS labels,
                   properties(n) AS props
            LIMIT $limit
        """, limit=limit)
        nodes = [dict(r) for r in nodes_result]

        edges_result = s.run("""
            MATCH (a)-[r]->(b)
            RETURN id(a) AS source, id(b) AS target,
                   type(r) AS rel_type
            LIMIT $limit
        """, limit=limit)
        edges = [dict(r) for r in edges_result]

    return {"nodes": nodes, "edges": edges}

