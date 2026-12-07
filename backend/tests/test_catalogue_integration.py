"""End-to-end tests with the team's real catalogue file (data/wheat_diseases.json).

Covers: seed script -> SQL repository -> disease API -> recommendation API,
including the ``treatment`` field that earlier versions silently dropped.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.repositories.disease_repository import SqlDiseaseRepository
from scripts.seed_diseases import load_records

CATALOGUE_PATH = Path(__file__).resolve().parents[1] / "data" / "wheat_diseases.json"


@pytest.fixture()
def catalogue_json() -> list[dict]:
    return json.loads(CATALOGUE_PATH.read_text(encoding="utf-8"))


@pytest.fixture()
def seeded_catalogue(app) -> list:
    records = load_records(CATALOGUE_PATH)
    repository = SqlDiseaseRepository(app.state.session_factory)

    async def _seed() -> None:
        for record in records:
            await repository.upsert(record)

    asyncio.run(_seed())
    return records


def test_seed_loader_keeps_treatment(catalogue_json: list[dict]) -> None:
    records = {record.name: record for record in load_records(CATALOGUE_PATH)}

    assert len(records) == len(catalogue_json) == 15
    for item in catalogue_json:
        assert list(records[item["name"]].treatment) == item["treatment"]


def test_list_endpoint_returns_whole_catalogue(
    client: TestClient, seeded_catalogue: list, catalogue_json: list[dict]
) -> None:
    response = client.get("/api/v1/diseases")

    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 15
    assert [item["name"] for item in body["items"]] == sorted(i["name"] for i in catalogue_json)


def test_list_endpoint_is_empty_before_seeding(client: TestClient) -> None:
    response = client.get("/api/v1/diseases")

    assert response.status_code == 200
    assert response.json() == {"items": [], "count": 0}


def test_disease_endpoint_serves_treatment_from_database(
    client: TestClient, seeded_catalogue: list, catalogue_json: list[dict]
) -> None:
    expected = next(item for item in catalogue_json if item["name"] == "yellow-rust")

    response = client.get("/api/v1/diseases/yellow-rust")

    assert response.status_code == 200
    body = response.json()
    assert body["treatment"] == expected["treatment"]
    assert body["symptoms"] == expected["symptoms"]
    assert body["severity"] == expected["severity"]


def test_frontend_style_slug_resolves_via_display_name(
    client: TestClient, seeded_catalogue: list
) -> None:
    # The frontend catalogue uses "powdery-mildew"; the backend slug is "mildew"
    # with display name "Powdery Mildew".
    response = client.get("/api/v1/diseases/powdery-mildew")

    assert response.status_code == 200
    assert response.json()["name"] == "mildew"


def test_every_catalogue_entry_has_recommendations(
    client: TestClient, seeded_catalogue: list, catalogue_json: list[dict]
) -> None:
    for item in catalogue_json:
        response = client.post(
            "/api/v1/recommendations",
            json={"crop": item["crop"], "disease": item["name"]},
        )
        assert response.status_code == 200, item["name"]
        steps = [rec["description"] for rec in response.json()["recommendations"]]
        assert steps == item["treatment"]


def test_reseeding_is_idempotent_and_keeps_treatment(
    client: TestClient, seeded_catalogue: list, app
) -> None:
    repository = SqlDiseaseRepository(app.state.session_factory)

    async def _reseed() -> None:
        for record in load_records(CATALOGUE_PATH):
            await repository.upsert(record)

    asyncio.run(_reseed())

    body = client.get("/api/v1/diseases").json()
    assert body["count"] == 15
    assert all(item["treatment"] for item in body["items"])
