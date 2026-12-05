"""Demo control: list scenarios, reset the memory, load a scenario (or all of them)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.demo import load_scenarios, plan, run_scenarios
from app.normalize import normalize_entity_name
from app.routes.deps import LockDep, MeshDep

router = APIRouter(prefix="/demo", tags=["demo"])


@router.get("/scenarios")
def scenarios() -> list[dict[str, Any]]:
    return [
        {
            "id": s.id,
            "title": s.title,
            "description": s.description,
            "look_for": s.look_for,
            "requires": s.requires,
            # The entities this scenario's facts are about, named as the memory stores them.
            # The UI compares them with the graph to show which scenarios are loaded right now.
            "entities": sorted(
                {normalize_entity_name(f.subject) for st in s.steps for f in st.facts}
            ),
            "steps": [
                {
                    "note": st.note,
                    "text": st.text,
                    "source": st.source.name,
                    "source_type": st.source.type,
                    "trust": st.source.trust,
                }
                for st in s.steps
            ],
            "questions": [q.question for q in s.questions],
        }
        for s in load_scenarios().values()
    ]


@router.post("/reset")
def reset(mesh: MeshDep, lock: LockDep) -> dict[str, str]:
    with lock:
        mesh.store.reset()
    return {"status": "reset"}


@router.post("/load/{scenario_id}")
def load(scenario_id: str, mesh: MeshDep, lock: LockDep, reset: bool = True) -> dict[str, Any]:
    """`all` loads every scenario. By default the memory is wiped first, so a scenario always
    starts from the same state and behaves exactly as described."""
    available = load_scenarios()
    ids = list(available) if scenario_id == "all" else [scenario_id]
    try:
        to_load = plan(ids, available)
    except KeyError as exc:
        raise HTTPException(404, str(exc.args[0])) from exc
    with lock:
        if reset:
            mesh.store.reset()
        report = run_scenarios(mesh, to_load)
    return {"loaded": [s.id for s in to_load], "report": report}
