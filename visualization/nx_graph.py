"""
visualization/nx_graph.py
────────────────────────────────────────────────────────────────
NetworkX-based graph visualization.
Renders a subgraph of query-relevant nodes and relationships
every time a query is processed — shows exactly which parts
of the knowledge graph contributed to the answer.
────────────────────────────────────────────────────────────────
"""

import logging
import webbrowser
from pathlib import Path
from typing import Optional

import networkx as nx
import plotly.graph_objects as go

log = logging.getLogger(__name__)

# ── Node styling per type ─────────────────────────────────────
NODE_COLORS = {
    "Company":       "#1D9E75",   # teal
    "Filing":        "#5DCAA5",   # light teal
    "Metric":        "#7F77DD",   # purple
    "DynamicMetric": "#AFA9EC",   # light purple
    "Segment":       "#534AB7",   # dark purple
    "Event":         "#D85A30",   # coral
    "Concept":       "#EF9F27",   # amber — dynamic relationships
    "Chunk":         "#888780",   # gray
}

NODE_SIZES = {
    "Company":       40,
    "Filing":        25,
    "Metric":        20,
    "DynamicMetric": 18,
    "Segment":       18,
    "Event":         15,
    "Concept":       22,
    "Chunk":         10,
}

EDGE_COLORS = {
    "FILED":              "#1D9E75",
    "HAS_METRIC":         "#7F77DD",
    "HAS_DYNAMIC_METRIC": "#AFA9EC",
    "NEXT_PERIOD":        "#534AB7",
    "COMPETES_WITH":      "#D85A30",
    "CONTAINS":           "#5DCAA5",
    "MENTIONS":           "#EF9F27",
    "HAS_CHUNK":          "#888780",
    "INCREASED":          "#639922",
    "DECREASED":          "#E24B4A",
    "DRIVEN_BY":          "#BA7517",
    "IMPACTS":            "#D85A30",
    "COMPARED_TO":        "#378ADD",
    "EXCEEDED":           "#639922",
}


def build_query_subgraph(
    driver,
    companies:  list[str],
    year_from:  Optional[int] = None,
    year_to:    Optional[int] = None,
    metric:     Optional[str] = None,
) -> nx.DiGraph:
    """
    Build a NetworkX directed graph of nodes relevant to the current query.
    Pulls from Neo4j: Company → Filing → Metric chains,
    dynamic Concept relationships, and peer edges.
    """
    G = nx.DiGraph()

    with driver.session() as s:

        # ── Company nodes ─────────────────────────────────────
        for company in companies:
            result = s.run("""
                MATCH (c:Company {name: $company})
                RETURN c.name AS name
            """, company=company.upper())
            for r in result:
                G.add_node(r["name"], label="Company",
                           display=r["name"], node_type="Company")

        # ── Filing → Metric chains ────────────────────────────
        for company in companies:
            query = """
                MATCH (c:Company {name: $company})-[:FILED]->(f:Filing)
                      -[:CONTAINS]->(m:Metric)
                WHERE ($year_from IS NULL OR f.year >= $year_from)
                  AND ($year_to   IS NULL OR f.year <= $year_to)
            """
            params = dict(company=company.upper(),
                          year_from=year_from, year_to=year_to)

            if metric:
                query += " AND toLower(m.name) CONTAINS $metric"
                params["metric"] = metric.lower()

            query += """
                RETURN f.doc_id AS filing, f.year AS year,
                       m.name AS metric_name, m.value AS value,
                       m.unit AS unit
                ORDER BY f.year
            """

            result = s.run(query, **params)
            for r in result:
                filing_id   = r["filing"]
                metric_id   = f"{company}_{r['year']}_{r['metric_name']}"
                metric_label = f"{r['metric_name']}\n{r['value']} {r['unit'] or ''}"

                # Filing node
                G.add_node(filing_id, label="Filing",
                           display=f"{company}\n{r['year']}",
                           node_type="Filing")
                # Metric node
                G.add_node(metric_id, label="Metric",
                           display=metric_label,
                           node_type="Metric")

                G.add_edge(company.upper(), filing_id,  rel="FILED")
                G.add_edge(filing_id,       metric_id,  rel="CONTAINS")

        # ── NEXT_PERIOD temporal chains ───────────────────────
        for company in companies:
            result = s.run("""
                MATCH (c:Company {name: $company})-[:HAS_METRIC]->(m1:Metric)
                      -[:NEXT_PERIOD]->(m2:Metric)
                WHERE ($year_from IS NULL OR m1.year >= $year_from)
                  AND ($year_to   IS NULL OR m2.year <= $year_to)
                  AND ($metric IS NULL OR toLower(m1.name) CONTAINS $metric)
                RETURN m1.metric_id AS id1, m2.metric_id AS id2,
                       m1.year AS y1, m2.year AS y2,
                       m1.name AS name
                LIMIT 50
            """, company=company.upper(),
                 year_from=year_from, year_to=year_to,
                 metric=metric.lower() if metric else None)

            for r in result:
                n1 = f"{company}_{r['y1']}_{r['name']}"
                n2 = f"{company}_{r['y2']}_{r['name']}"
                if n1 in G and n2 in G:
                    G.add_edge(n1, n2, rel="NEXT_PERIOD")

        # ── Dynamic Concept relationships ─────────────────────
        for company in companies:
            result = s.run("""
                MATCH (src:Concept {company: $company})-[r]->(tgt:Concept {company: $company})
                WHERE ($year_from IS NULL OR r.year >= $year_from)
                  AND ($year_to   IS NULL OR r.year <= $year_to)
                RETURN src.name AS src, type(r) AS rel, tgt.name AS tgt,
                       r.year AS year, r.confidence AS conf
                ORDER BY r.confidence DESC
                LIMIT 40
            """, company=company.upper(),
                 year_from=year_from, year_to=year_to)

            for r in result:
                src_id = f"concept_{company}_{r['src'][:30]}"
                tgt_id = f"concept_{company}_{r['tgt'][:30]}"
                G.add_node(src_id, label="Concept",
                           display=r["src"][:30], node_type="Concept")
                G.add_node(tgt_id, label="Concept",
                           display=r["tgt"][:30], node_type="Concept")
                G.add_edge(src_id, tgt_id, rel=r["rel"],
                           confidence=r["conf"] or 0)

        # ── COMPETES_WITH peer edges ──────────────────────────
        if len(companies) > 1:
            for i, c1 in enumerate(companies):
                for c2 in companies[i+1:]:
                    result = s.run("""
                        MATCH (a:Company {name: $c1})-[:COMPETES_WITH]->(b:Company {name: $c2})
                        RETURN a.name AS a, b.name AS b
                    """, c1=c1.upper(), c2=c2.upper())
                    for r in result:
                        G.add_edge(r["a"], r["b"], rel="COMPETES_WITH")

    log.info("Query subgraph: %d nodes, %d edges",
             G.number_of_nodes(), G.number_of_edges())
    return G


def render_query_graph(
    G:           nx.DiGraph,
    companies:   list[str],
    query:       str,
    output_path: str = "visualization/query_graph.html",
    auto_open:   bool = True,
) -> str:
    """
    Render the query subgraph as an interactive Plotly HTML file.
    Opens automatically in browser after every query.
    """
    if G.number_of_nodes() == 0:
        log.warning("Empty graph — nothing to visualize")
        return ""

    # layout
    try:
        pos = nx.spring_layout(G, k=2.5, iterations=60, seed=42)
    except Exception:
        pos = nx.random_layout(G, seed=42)

    # ── edge traces ───────────────────────────────────────────
    edge_traces = []
    for u, v, data in G.edges(data=True):
        rel_type = data.get("rel", "RELATED")
        color    = EDGE_COLORS.get(rel_type, "#888780")
        x0, y0  = pos.get(u, (0, 0))
        x1, y1  = pos.get(v, (0, 0))

        edge_traces.append(go.Scatter(
            x=[x0, x1, None], y=[y0, y1, None],
            mode="lines",
            line=dict(width=1.5, color=color),
            hoverinfo="text",
            text=rel_type,
            showlegend=False,
        ))

        # arrow annotation
        edge_traces.append(go.Scatter(
            x=[(x0 + x1) / 2], y=[(y0 + y1) / 2],
            mode="text",
            text=[rel_type.replace("_", " ").lower()],
            textfont=dict(size=8, color=color),
            hoverinfo="none",
            showlegend=False,
        ))

    # ── node trace ────────────────────────────────────────────
    node_x, node_y       = [], []
    node_colors_list     = []
    node_sizes_list      = []
    node_texts           = []
    node_hovers          = []

    for node in G.nodes():
        data      = G.nodes[node]
        ntype     = data.get("node_type", "Chunk")
        display   = data.get("display", str(node))
        x, y      = pos.get(node, (0, 0))

        node_x.append(x)
        node_y.append(y)
        node_colors_list.append(NODE_COLORS.get(ntype, "#888780"))
        node_sizes_list.append(NODE_SIZES.get(ntype, 12))
        node_texts.append(display[:20])
        node_hovers.append(f"<b>{ntype}</b><br>{display}<br>ID: {str(node)[:40]}")

    node_trace = go.Scatter(
        x=node_x, y=node_y,
        mode="markers+text",
        marker=dict(
            size=node_sizes_list,
            color=node_colors_list,
            line=dict(width=1, color="#ffffff"),
        ),
        text=node_texts,
        textposition="top center",
        textfont=dict(size=9),
        hovertext=node_hovers,
        hoverinfo="text",
        showlegend=False,
    )

    # ── legend ────────────────────────────────────────────────
    legend_traces = []
    shown = set()
    for node in G.nodes():
        ntype = G.nodes[node].get("node_type", "Chunk")
        if ntype not in shown:
            shown.add(ntype)
            legend_traces.append(go.Scatter(
                x=[None], y=[None],
                mode="markers",
                marker=dict(size=10, color=NODE_COLORS.get(ntype, "#888780")),
                name=ntype,
                showlegend=True,
            ))

    # ── layout ────────────────────────────────────────────────
    title = (f"Query Graph — {', '.join(companies)}<br>"
             f"<sub>{query[:80]}</sub>")

    fig = go.Figure(
        data  = edge_traces + [node_trace] + legend_traces,
        layout= go.Layout(
            title       = dict(text=title, font=dict(size=14)),
            showlegend  = True,
            hovermode   = "closest",
            template    = "plotly_dark",
            height      = 700,
            margin      = dict(b=20, l=5, r=5, t=60),
            xaxis       = dict(showgrid=False, zeroline=False, showticklabels=False),
            yaxis       = dict(showgrid=False, zeroline=False, showticklabels=False),
            paper_bgcolor = "#1a1918",
            plot_bgcolor  = "#1a1918",
            legend      = dict(
                bgcolor    = "#2c2c2a",
                bordercolor= "#444441",
                borderwidth= 1,
                font       = dict(color="#e0ddd6"),
            ),
        ),
    )

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(output_path)
    log.info("Query graph saved → %s  (%d nodes, %d edges)",
             output_path, G.number_of_nodes(), G.number_of_edges())

    if auto_open:
        webbrowser.open(f"file:///{Path(output_path).resolve()}")

    return output_path


def visualize_query(
    driver,
    companies:   list[str],
    query:       str,
    year_from:   Optional[int] = None,
    year_to:     Optional[int] = None,
    metric:      Optional[str] = None,
    output_path: str = "visualization/query_graph.html",
    auto_open:   bool = True,
) -> str:
    """
    Main entry point — call this after every query.
    Builds the subgraph and renders it.
    Returns path to HTML file.
    """
    G = build_query_subgraph(
        driver    = driver,
        companies = companies,
        year_from = year_from,
        year_to   = year_to,
        metric    = metric,
    )
    return render_query_graph(
        G           = G,
        companies   = companies,
        query       = query,
        output_path = output_path,
        auto_open   = auto_open,
    )


def print_graph_stats(G: nx.DiGraph) -> None:
    """Print graph connectivity stats to console."""
    print(f"\n{'─'*50}")
    print(f"  QUERY GRAPH CONNECTIVITY")
    print(f"{'─'*50}")
    print(f"  Nodes        : {G.number_of_nodes()}")
    print(f"  Edges        : {G.number_of_edges()}")
    if G.number_of_nodes() > 0:
        print(f"  Density      : {nx.density(G):.4f}")
        # count by type
        type_counts = {}
        for node in G.nodes():
            t = G.nodes[node].get("node_type", "Unknown")
            type_counts[t] = type_counts.get(t, 0) + 1
        for t, count in sorted(type_counts.items()):
            print(f"  {t:<15}: {count}")
        # edge type counts
        rel_counts = {}
        for _, _, data in G.edges(data=True):
            r = data.get("rel", "UNKNOWN")
            rel_counts[r] = rel_counts.get(r, 0) + 1
        print(f"\n  Relationships:")
        for r, count in sorted(rel_counts.items()):
            print(f"    {r:<25}: {count}")
    print(f"{'─'*50}\n")
