"""Domain types for disease information."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DiseaseRecord:
    """Disease catalogue entry.

    Records are imported from the team-curated catalogue
    (``data/wheat_diseases.json``) by ``scripts.seed_diseases``. The backend
    never invents catalogue or treatment content.
    """

    name: str                       # canonical slug, e.g. "yellow-rust"
    display_name: str               # e.g. "Yellow Rust"
    crop: str                       # e.g. "Wheat"
    description: str
    symptoms: tuple[str, ...]
    causes: str
    severity: str                   # "low" | "medium" | "high"
    # Curated management steps from the catalogue (may be empty).
    treatment: tuple[str, ...] = ()
