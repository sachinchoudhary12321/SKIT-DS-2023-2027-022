"""Recommendation business logic.

Recommendations come exclusively from the team-curated disease catalogue
(``data/wheat_diseases.json`` -> ``diseases.treatment``). The service never
generates or invents agronomic advice: an unknown disease is a 404, and a
catalogue entry without treatment steps yields an empty list.

Future work (not implemented here): weighting by the risk-analysis
pathology risk index / uncertainty gating, which needs the model's full
probability vector, and LLM-generated advisories.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.core.exceptions import DiseaseNotFoundError
from app.domain.disease import DiseaseRecord
from app.repositories.disease_repository import DiseaseRepository
from app.schemas.recommendation import RecommendationContext, RecommendationItem

RECOMMENDATION_SOURCE = "disease-catalogue"


@dataclass(frozen=True)
class RecommendationResult:
    """Catalogue-backed recommendations for one disease."""

    disease: DiseaseRecord
    items: list[RecommendationItem]
    source: str = RECOMMENDATION_SOURCE


class RecommendationService:
    """Turns a detected disease into the catalogue's management steps."""

    def __init__(self, disease_repository: DiseaseRepository) -> None:
        self._disease_repository = disease_repository

    async def recommend(
        self,
        *,
        crop: str,
        disease: str,
        confidence: float | None = None,
        context: RecommendationContext | None = None,
    ) -> RecommendationResult:
        """Return the curated steps for ``disease`` on ``crop``.

        ``confidence`` and ``context`` are accepted for forward compatibility
        but do not change the curated content.

        Raises:
            DiseaseNotFoundError: the disease is not catalogued for this crop.
        """
        record = await self._disease_repository.get_by_name(disease)
        if record is None:
            raise DiseaseNotFoundError(f"Disease '{disease}' is not in the catalogue.")

        if record.crop and crop.strip().lower() != record.crop.strip().lower():
            raise DiseaseNotFoundError(
                f"Disease '{disease}' is not catalogued for crop '{crop}'."
            )

        items = [
            RecommendationItem(
                category="treatment",
                title=f"{record.display_name}: step {index}",
                description=step,
            )
            for index, step in enumerate(record.treatment, start=1)
        ]
        return RecommendationResult(disease=record, items=items)
