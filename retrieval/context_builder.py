"""
retrieval/context_builder.py
────────────────────────────────────────────────────────────────
Merges Qdrant vector chunks and Neo4j graph triples into a
structured context string for the LLM.
────────────────────────────────────────────────────────────────
"""

from typing import Optional


def build_temporal_context(
    vector_chunks: list[dict],
    graph_metrics: list[dict],
    company:       str,
    year_from:     int,
    year_to:       int,
    query:         str,
) -> str:
    parts = [
        f"# Temporal Analysis: {company} ({year_from}–{year_to})",
        f"## Query: {query}\n",
    ]

    if graph_metrics:
        parts.append("## Structured Metrics (from Knowledge Graph)")
        parts.append("| Year | Metric | Value | Unit |")
        parts.append("|------|--------|-------|------|")
        for m in graph_metrics:
            parts.append(
                f"| {m.get('year','')} | {m.get('metric','')} "
                f"| {m.get('value','')} | {m.get('unit','')} |"
            )
        parts.append("")

    if vector_chunks:
        parts.append("## Relevant Text Passages (from Annual Reports)")
        seen = set()
        for chunk in vector_chunks:
            key = chunk.get("chunk_id", "")
            if key in seen:
                continue
            seen.add(key)
            parts.append(
                f"\n**[{chunk.get('company','')} {chunk.get('year','')} "
                f"{chunk.get('form','')} — {chunk.get('section','')}]**"
            )
            parts.append(chunk.get("text", "")[:800])

    return "\n".join(parts)


def build_peer_context(
    vector_chunks:  list[dict],
    graph_metrics:  list[dict],
    companies:      list[str],
    query:          str,
    year_from:      Optional[int] = None,
    year_to:        Optional[int] = None,
) -> str:
    period = f"{year_from}–{year_to}" if year_from and year_to else "all years"
    parts  = [
        f"# Peer Comparison: {', '.join(companies)} ({period})",
        f"## Query: {query}\n",
    ]

    if graph_metrics:
        parts.append("## Structured Metrics (from Knowledge Graph)")
        parts.append("| Company | Year | Metric | Value | Unit |")
        parts.append("|---------|------|--------|-------|------|")
        for m in graph_metrics:
            parts.append(
                f"| {m.get('company','')} | {m.get('year','')} "
                f"| {m.get('metric','')} | {m.get('value','')} "
                f"| {m.get('unit','')} |"
            )
        parts.append("")

    if vector_chunks:
        parts.append("## Relevant Text Passages (from Annual Reports)")
        seen = set()
        for chunk in vector_chunks:
            key = chunk.get("chunk_id", "")
            if key in seen:
                continue
            seen.add(key)
            parts.append(
                f"\n**[{chunk.get('company','')} {chunk.get('year','')} "
                f"{chunk.get('form','')} — {chunk.get('section','')}]**"
            )
            parts.append(chunk.get("text", "")[:800])

    return "\n".join(parts)


def build_generic_context(vector_chunks: list[dict], query: str) -> str:
    parts = [f"# Financial Intelligence Query\n## Query: {query}\n",
             "## Relevant Passages"]
    seen  = set()
    for chunk in vector_chunks:
        key = chunk.get("chunk_id", "")
        if key in seen:
            continue
        seen.add(key)
        parts.append(
            f"\n**[{chunk.get('company','')} {chunk.get('year','')} "
            f"— {chunk.get('section','')}]**"
        )
        parts.append(chunk.get("text", "")[:800])
    return "\n".join(parts)
