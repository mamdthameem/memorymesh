"""Small builders so tests read like the scenarios they describe. All data is fictional."""

from datetime import UTC, datetime

from app.models import FactDraft, FactRef, SourceInput, SourceType

# A fixed "now" so recorded_at / retracted_at are deterministic
NOW = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)


def day(year: int, month: int, d: int = 1) -> datetime:
    return datetime(year, month, d, tzinfo=UTC)


def source(name: str = "deploy-log", trust: float = 0.9, kind: SourceType = SourceType.SYSTEM_LOG):
    return SourceInput(type=kind, name=name, trust=trust)


def draft(
    subject: str,
    predicate: str,
    obj: str,
    *,
    when: datetime | None = None,
    context: dict[str, str] | None = None,
    object_type: str = "value",
    depends_on: list[FactRef] | None = None,
) -> FactDraft:
    return FactDraft(
        subject=subject,
        predicate=predicate,
        object=obj,
        object_type=object_type,
        valid_from=when,
        context=context or {},
        depends_on=depends_on or [],
    )
