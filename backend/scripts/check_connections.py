"""Check that the keys in .env work, without ever printing them.

    python backend/scripts/check_connections.py

Checks: Groq key valid + configured model still offered; Neo4j reachable + node count.
Exit code 0 = everything OK, 1 = something failed. Run it before demos, deploys and evaluation
(Aura Free instances can pause when idle).
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `app` importable

from app.config import get_settings  # noqa: E402
from app.store.neo4j_connection import create_neo4j_driver  # noqa: E402


def check_groq() -> bool:
    s = get_settings()
    if not s.groq_api_key:
        print("[Groq]  FAIL  GROQ_API_KEY is empty")
        return False
    request = urllib.request.Request(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {s.groq_api_key}", "User-Agent": "memorymesh/0.1"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            models = {m["id"] for m in json.load(response)["data"]}
    except urllib.error.HTTPError as exc:
        print(f"[Groq]  FAIL  HTTP {exc.code} (401 = wrong key)")
        return False
    except OSError as exc:
        print(f"[Groq]  FAIL  {type(exc).__name__}: {exc}")
        return False
    if s.groq_model not in models:
        print(f"[Groq]  FAIL  key OK, but model '{s.groq_model}' is not offered. Options:")
        print("        " + ", ".join(sorted(models)))
        return False
    print(f"[Groq]  OK    key valid, model '{s.groq_model}' available")
    return True


def check_neo4j() -> bool:
    s = get_settings()
    try:
        with create_neo4j_driver(s) as driver:
            driver.verify_connectivity()
            records, _, _ = driver.execute_query(
                "MATCH (n) RETURN count(n) AS nodes", database_=s.neo4j_database
            )
            agent = driver.get_server_info().agent
    except Exception as exc:  # any failure here is a "not reachable" for this check
        print(f"[Neo4j] FAIL  {type(exc).__name__}: {str(exc)[:200]}")
        print("        Is the Aura instance running (not paused) in console.neo4j.io?")
        return False
    print(f"[Neo4j] OK    {agent}, database '{s.neo4j_database}', {records[0]['nodes']} nodes")
    return True


if __name__ == "__main__":
    results = [check_groq(), check_neo4j()]
    sys.exit(0 if all(results) else 1)
