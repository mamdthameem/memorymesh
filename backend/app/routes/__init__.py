"""HTTP routes (listed in the README's API section). Each module owns one area of the API."""

from app.routes import conflicts, demo, facts, graph, ingest, query, system

ALL_ROUTERS = [
    system.router,
    ingest.router,
    facts.router,
    conflicts.router,
    query.router,
    graph.router,
    demo.router,
]
