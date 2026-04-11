"""
visualization/graph_viz.py
────────────────────────────────────────────────────────────────
Graph visualization using PyVis (interactive HTML) and
Plotly (static charts for metrics).

Functions:
  visualize_full_graph()     → interactive HTML of full Neo4j graph
  visualize_company_graph()  → subgraph for one company
  visualize_temporal_chart() → line chart of metric over time
  visualize_peer_chart()     → bar chart comparing companies
────────────────────────────────────────────────────────────────
"""

import logging
from pathlib import Path
from typing import Optional

from pyvis.network import Network
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd

from indexing.graph_store import (
    get_driver,
    get_full_graph_data,
    get_temporal_metrics,
    get_peer_metrics,
)

log = logging.getLogger(__name__)

# color map per node label
NODE_COLORS = {
    "Company":  "#1D9E75",   # teal
    "Filing":   "#5DCAA5",   # light teal
    "Metric":   "#7F77DD",   # purple
    "Segment":  "#AFA9EC",   # light purple
    "Event":    "#D85A30",   # coral
    "Chunk":    "#888780",   # gray
}

NODE_SIZES = {
    "Company": 30,
    "Filing":  20,
    "Metric":  15,
    "Segment": 15,
    "Event":   12,
    "Chunk":   10,
}


def visualize_full_graph(
    output_path: str = "visualization/graph_full.html",
    limit:       int = 300,
) -> str:
    """
    Export interactive PyVis graph of the full Neo4j knowledge graph.
    Opens in browser. Returns path to HTML file.
    """
    driver = get_driver()
    data   = get_full_graph_data(driver, limit=limit)
    driver.close()

    net = Network(
        height          = "900px",
        width           = "100%",
        bgcolor         = "#1a1918",
        font_color      = "#e0ddd6",
        directed        = True,
        notebook        = False,
        select_menu     = True,
        filter_menu     = True,
    )
    net.barnes_hut(gravity=-8000, central_gravity=0.3, spring_length=120)

    # add nodes
    node_id_map = {}
    for node in data["nodes"]:
        label     = node["labels"][0] if node["labels"] else "Unknown"
        props     = node["props"]
        node_id   = node["id"]
        node_id_map[node_id] = node_id

        # pick display name
        display = (
            props.get("name") or
            props.get("doc_id") or
            props.get("metric_id") or
            props.get("chunk_id") or
            str(node_id)
        )
        if label == "Metric":
            display = f"{props.get('name','')} ({props.get('year','')})"
        if label == "Filing":
            display = props.get("doc_id", str(node_id))

        title = "<br>".join(f"{k}: {v}" for k, v in props.items()
                            if k not in ("text",) and v)

        net.add_node(
            node_id,
            label = display[:30],
            title = title,
            color = NODE_COLORS.get(label, "#888780"),
            size  = NODE_SIZES.get(label, 12),
            group = label,
        )

    # add edges
    for edge in data["edges"]:
        net.add_edge(
            edge["source"],
            edge["target"],
            title = edge["rel_type"],
            label = edge["rel_type"],
            color = "#444441",
            width = 1,
        )

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    net.save_graph(output_path)
    log.info("Full graph saved → %s  (nodes=%d  edges=%d)",
             output_path, len(data["nodes"]), len(data["edges"]))
    return output_path


def visualize_company_subgraph(
    company:     str,
    output_path: Optional[str] = None,
) -> str:
    """Subgraph for a single company — filings, metrics, segments, events."""
    if not output_path:
        output_path = f"visualization/{company}_graph.html"

    driver = get_driver()
    with driver.session() as s:
        result = s.run("""
            MATCH (c:Company {name: $company})-[r1]->(n1)
            OPTIONAL MATCH (n1)-[r2]->(n2)
            RETURN c, r1, n1, r2, n2
            LIMIT 200
        """, company=company.upper())
        rows = list(result)
    driver.close()

    net = Network(
        height     = "800px",
        width      = "100%",
        bgcolor    = "#1a1918",
        font_color = "#e0ddd6",
        directed   = True,
        notebook   = False,
    )
    net.barnes_hut()

    added_nodes = set()

    def add_node(node):
        nid   = node.element_id
        label = list(node.labels)[0] if node.labels else "Unknown"
        props = dict(node)
        if nid in added_nodes:
            return nid
        added_nodes.add(nid)
        display = (
            props.get("name") or props.get("doc_id") or
            props.get("metric_id") or str(nid)
        )
        if label == "Metric":
            display = f"{props.get('name','')} ({props.get('year','')})"
        net.add_node(
            nid,
            label = str(display)[:30],
            color = NODE_COLORS.get(label, "#888780"),
            size  = NODE_SIZES.get(label, 12),
            group = label,
        )
        return nid

    for row in rows:
        try:
            c_id  = add_node(row["c"])
            n1_id = add_node(row["n1"])
            net.add_edge(c_id, n1_id, title=row["r1"].type,
                         color="#444441", width=1)
            if row["n2"] and row["r2"]:
                n2_id = add_node(row["n2"])
                net.add_edge(n1_id, n2_id, title=row["r2"].type,
                             color="#444441", width=1)
        except Exception:
            pass

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    net.save_graph(output_path)
    log.info("Company subgraph saved → %s", output_path)
    return output_path


def visualize_temporal_chart(
    company:     str,
    metric:      str,
    year_from:   int,
    year_to:     int,
    output_path: Optional[str] = None,
) -> go.Figure:
    """Line chart of a metric over time for one company."""
    driver  = get_driver()
    records = get_temporal_metrics(driver, company, metric, year_from, year_to)
    driver.close()

    if not records:
        log.warning("No data for %s %s %d-%d", company, metric, year_from, year_to)
        return go.Figure()

    df = pd.DataFrame(records)
    df["value_num"] = pd.to_numeric(df["value"], errors="coerce")

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x    = df["year"],
        y    = df["value_num"],
        mode = "lines+markers",
        name = metric,
        line = dict(color="#1D9E75", width=3),
        marker= dict(size=8),
    ))
    fig.update_layout(
        title      = f"{company} — {metric} ({year_from}–{year_to})",
        xaxis_title= "Year",
        yaxis_title= df["unit"].iloc[0] if "unit" in df.columns else "Value",
        template   = "plotly_dark",
        height     = 450,
    )

    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        fig.write_html(output_path)
        log.info("Temporal chart saved → %s", output_path)

    return fig


def visualize_peer_chart(
    companies:   list[str],
    metric:      str,
    year_from:   Optional[int] = None,
    year_to:     Optional[int] = None,
    output_path: Optional[str] = None,
) -> go.Figure:
    """Grouped bar chart comparing a metric across companies."""
    driver  = get_driver()
    records = get_peer_metrics(driver, companies, metric, year_from, year_to)
    driver.close()

    if not records:
        log.warning("No peer data for %s", metric)
        return go.Figure()

    df = pd.DataFrame(records)
    df["value_num"] = pd.to_numeric(df["value"], errors="coerce")

    fig = px.bar(
        df,
        x         = "year",
        y         = "value_num",
        color     = "company",
        barmode   = "group",
        title     = f"Peer Comparison — {metric}",
        template  = "plotly_dark",
        height    = 450,
        color_discrete_sequence=px.colors.qualitative.Set2,
    )
    fig.update_layout(
        xaxis_title = "Year",
        yaxis_title = "Value",
    )

    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        fig.write_html(output_path)
        log.info("Peer chart saved → %s", output_path)

    return fig


def print_graph_summary(driver=None) -> None:
    """Print node and relationship counts to console."""
    from indexing.graph_store import get_graph_summary
    if driver is None:
        driver = get_driver()
    summary = get_graph_summary(driver)
    driver.close()

    print("\n" + "═" * 50)
    print("  KNOWLEDGE GRAPH SUMMARY")
    print("═" * 50)
    for label, count in summary.items():
        print(f"  {label:<20} {count:>8,}")
    print("═" * 50 + "\n")
