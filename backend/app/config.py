"""Configuration: secrets from the environment, and every tunable threshold in one place.

Rule from CLAUDE.md: thresholds live here, never as magic numbers scattered through the code.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py -> parents[2] is the repository root, where `.env` lives
REPO_ROOT = Path(__file__).resolve().parents[2]


class Thresholds(BaseModel):
    """Numbers that control how the contradiction engine behaves.

    Kept in code (not .env) so that tests and eval runs are reproducible.
    """

    model_config = ConfigDict(frozen=True)

    # --- Conflict handling ---
    # When two facts conflict, both lose confidence: c = c * conflict_penalty
    conflict_penalty: float = 0.6
    # Confidence never drops below this, so a fact is never silently "zeroed out"
    min_confidence: float = 0.05
    # A source / fact counts as "credible" at or above this level (rule 8: CONFLICT)
    credible_threshold: float = 0.5

    # --- Rejection (rule 7) ---
    # A new fact is rejected only if the existing fact is well established...
    reject_min_existing_confidence: float = 0.8
    # ...and the new source's trust is at least this much lower than that confidence
    reject_trust_gap: float = 0.3

    # --- User resolution in the Conflict Inbox ---
    user_resolution_confidence: float = 0.95

    # --- Dependency propagation (Section 5.4) ---
    dependency_max_depth: int = 3
    # Each hop away from the changed fact multiplies confidence by this factor
    dependency_decay: float = 0.8

    # Predicates not in the registry are treated as single-valued, so that a new value is
    # checked against the old one instead of silently piling up next to it.
    default_cardinality: str = "single"


THRESHOLDS = Thresholds()


class Settings(BaseSettings):
    """Secrets and connection settings, read from environment variables or `.env`."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    llm_provider: str = "groq"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    gemini_api_key: str = ""
    gemini_model: str = ""
    llm_timeout_seconds: float = 20.0
    llm_cache_dir: str = ".cache/llm"

    neo4j_uri: str = ""
    neo4j_username: str = ""  # same variable name as Aura's downloaded credentials file
    neo4j_password: str = ""
    neo4j_database: str = "neo4j"
    # All nodes are tagged with this namespace; tests and eval use their own, so they never
    # touch the demo memory (Aura Free has only one database).
    neo4j_namespace: str = "main"

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    cors_origins: str = "http://localhost:5173"


@lru_cache
def get_settings() -> Settings:
    """Load settings once per process."""
    return Settings()
