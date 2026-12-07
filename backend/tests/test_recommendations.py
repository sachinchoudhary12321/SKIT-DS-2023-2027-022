"""Tests for the catalogue-backed recommendation endpoint."""
from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from app.domain.disease import DiseaseRecord
from app.repositories.disease_repository import SqlDiseaseRepository

RECOMMENDATIONS_URL = "/api/v1/recommendations"

_VALID_PAYLOAD: dict = {
    "crop": "wheat",
    "disease": "test-rust",
    "confidence": 0.92,
    "context": {"location": "Jaipur", "growth_stage": "flowering"},
}


@pytest.fixture()
def seeded_disease(app) -> DiseaseRecord:
    record = DiseaseRecord(
        name="test-rust",
        display_name="Test Rust",
        crop="Wheat",
        description="Synthetic catalogue entry used only by tests.",
        symptoms=("Synthetic symptom",),
        causes="Synthetic cause",
        severity="high",
        treatment=("Synthetic step one", "Synthetic step two"),
    )
    asyncio.run(SqlDiseaseRepository(app.state.session_factory).upsert(record))
    return record


def test_catalogued_disease_returns_curated_steps(
    client: TestClient, seeded_disease: DiseaseRecord
) -> None:
    response = client.post(RECOMMENDATIONS_URL, json=_VALID_PAYLOAD)

    assert response.status_code == 200
    body = response.json()
    assert body["disease"] == "test-rust"
    assert body["display_name"] == "Test Rust"
    assert body["severity"] == "high"
    assert body["source"] == "disease-catalogue"
    assert [item["description"] for item in body["recommendations"]] == [
        "Synthetic step one",
        "Synthetic step two",
    ]
    assert {item["category"] for item in body["recommendations"]} == {"treatment"}
    assert body["generated_at"]


def test_display_name_and_case_are_accepted(
    client: TestClient, seeded_disease: DiseaseRecord
) -> None:
    payload = {**_VALID_PAYLOAD, "crop": "WHEAT", "disease": "Test Rust", "context": {}}
    response = client.post(RECOMMENDATIONS_URL, json=payload)

    assert response.status_code == 200
    assert response.json()["disease"] == "test-rust"


def test_unknown_disease_returns_404(client: TestClient) -> None:
    payload = {**_VALID_PAYLOAD, "disease": "not-in-catalogue"}
    response = client.post(RECOMMENDATIONS_URL, json=payload)

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "DISEASE_NOT_FOUND"
    assert set(error) >= {"code", "message", "details"}


def test_wrong_crop_returns_404(client: TestClient, seeded_disease: DiseaseRecord) -> None:
    payload = {**_VALID_PAYLOAD, "crop": "tomato"}
    response = client.post(RECOMMENDATIONS_URL, json=payload)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DISEASE_NOT_FOUND"


def test_entry_without_treatment_returns_empty_list(client: TestClient, app) -> None:
    asyncio.run(
        SqlDiseaseRepository(app.state.session_factory).upsert(
            DiseaseRecord(
                name="no-steps",
                display_name="No Steps",
                crop="Wheat",
                description="",
                symptoms=(),
                causes="",
                severity="low",
            )
        )
    )
    response = client.post(RECOMMENDATIONS_URL, json={"crop": "wheat", "disease": "no-steps"})

    assert response.status_code == 200
    assert response.json()["recommendations"] == []


def test_missing_required_field_returns_422(client: TestClient) -> None:
    response = client.post(RECOMMENDATIONS_URL, json={"crop": "wheat"})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["details"]  # field-level details present


def test_invalid_confidence_returns_422(client: TestClient) -> None:
    payload = {**_VALID_PAYLOAD, "confidence": 1.5}  # outside [0, 1]

    response = client.post(RECOMMENDATIONS_URL, json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_empty_body_returns_422(client: TestClient) -> None:
    response = client.post(RECOMMENDATIONS_URL, json={})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
