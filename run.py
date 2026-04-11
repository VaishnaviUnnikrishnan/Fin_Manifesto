"""
run.py
────────────────────────────────────────────────────────────────
Single entry point for the Graph RAG system.

Usage:
  python run.py index              → run full indexing pipeline
  python run.py query              → interactive query CLI
  python run.py api                → start FastAPI server
  python run.py visualize          → generate graph visualizations
  python run.py visualize company  → visualize one company
────────────────────────────────────────────────────────────────
"""

import sys
import logging

logging.basicConfig(
    level  = logging.INFO,
    format = "%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt= "%H:%M:%S",
)
log = logging.getLogger(__name__)


def run_index():
    from indexing.pipeline import run
    run()


def run_query_cli():
    from agents.graph_rag_agent import run_query
    from visualization.graph_viz import print_graph_summary
    from indexing.graph_store import get_driver

    print("\n" + "═" * 60)
    print("  GRAPH RAG — FINANCIAL INTELLIGENCE ENGINE")
    print("  Type 'quit' to exit | 'summary' for graph stats")
    print("  'viz' to open graph in browser")
    print("═" * 60)

    # print graph summary on start
    try:
        driver = get_driver()
        print_graph_summary(driver)
    except Exception as e:
        log.warning("Could not connect to Neo4j: %s", e)

    while True:
        try:
            query = input("\nQuery > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")
            break

        if not query:
            continue
        if query.lower() == "quit":
            break
        if query.lower() == "summary":
            try:
                driver = get_driver()
                print_graph_summary(driver)
            except Exception as e:
                print(f"Error: {e}")
            continue
        if query.lower() == "viz":
            try:
                from visualization.graph_viz import visualize_full_graph
                import webbrowser
                path = visualize_full_graph()
                webbrowser.open(f"file://{path}")
                print(f"Graph opened in browser: {path}")
            except Exception as e:
                print(f"Visualization error: {e}")
            continue

        try:
            print("\nProcessing...")
            result = run_query(query)
            print(f"\n{'═'*60}")
            print(f"Intent   : {result.intent}")
            print(f"Companies: {', '.join(result.companies)}")
            if result.year_from:
                print(f"Period   : {result.year_from} – {result.year_to}")
            if result.graph_metrics:
                print(f"Metrics  : {len(result.graph_metrics)} data points from graph")
            print(f"Sources  : {len(result.sources)} chunks retrieved")
            print(f"{'─'*60}")
            print("\nANSWER:")
            print(result.answer)
            print(f"{'═'*60}")
        except Exception as e:
            log.error("Query error: %s", e)
            print(f"Error: {e}")


def run_api():
    import uvicorn
    uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=False)


def run_visualize():
    from visualization.graph_viz import (
        visualize_full_graph,
        visualize_company_subgraph,
        print_graph_summary,
    )
    from indexing.graph_store import get_driver
    import webbrowser

    driver = get_driver()
    print_graph_summary(driver)
    driver.close()

    company = None
    if len(sys.argv) > 2:
        company = sys.argv[2].upper()

    if company:
        print(f"\nGenerating subgraph for {company}...")
        path = visualize_company_subgraph(company)
    else:
        print("\nGenerating full knowledge graph...")
        path = visualize_full_graph()

    print(f"Graph saved → {path}")
    webbrowser.open(f"file://{path}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "query"

    if cmd == "index":
        run_index()
    elif cmd == "query":
        run_query_cli()
    elif cmd == "api":
        run_api()
    elif cmd == "visualize":
        run_visualize()
    else:
        print(f"Unknown command: {cmd}")
        print("Usage: python run.py [index|query|api|visualize]")
