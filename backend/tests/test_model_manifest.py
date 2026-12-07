"""Manifest validation, label mapping and the manifest builder script."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.ml.model_loader import ModelManifest
from scripts.build_model_manifest import build_manifest, load_class_labels, main, slugify

CATALOGUE_PATH = Path(__file__).resolve().parents[1] / "data" / "wheat_diseases.json"

# Labels exactly as model_development.ipynb produces them (lower-cased folder
# names, '_' -> ' '), keyed by output index like clean_classes.json.
NOTEBOOK_CLASSES = {
    label: index
    for index, label in enumerate(
        [
            "aphid", "black rust", "blast", "brown rust", "common root rot",
            "fusarium head blight", "healthy", "leaf blight", "mildew", "mite",
            "septoria", "smut", "stem fly", "tan spot", "yellow rust",
        ]
    )
}


def _base_manifest(**overrides) -> dict:
    payload = {
        "artifact_format": "keras_image_classifier",
        "class_labels": ["a", "b"],
        "input": {"width": 4, "height": 4, "mean": [0, 0, 0], "std": [1, 1, 1]},
        "output_activation": "none",
    }
    payload.update(overrides)
    return payload


def test_catalogue_names_must_reference_existing_labels() -> None:
    with pytest.raises(ValidationError):
        ModelManifest.model_validate(_base_manifest(catalogue_names={"zzz": "slug"}))


def test_unmapped_label_is_kept_as_is() -> None:
    manifest = ModelManifest.model_validate(_base_manifest(catalogue_names={"a": "alpha"}))

    assert manifest.disease_name_for("a") == "alpha"
    assert manifest.disease_name_for("b") == "b"


def test_unknown_artifact_format_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ModelManifest.model_validate(_base_manifest(artifact_format="onnx_classifier"))


def test_slugify() -> None:
    assert slugify("Black Rust") == "black-rust"
    assert slugify("fusarium_head_blight") == "fusarium-head-blight"


def test_builder_requires_explicit_alias_for_smut(tmp_path: Path) -> None:
    classes = tmp_path / "clean_classes.json"
    classes.write_text(json.dumps(NOTEBOOK_CLASSES), encoding="utf-8")
    slugs = {item["name"] for item in json.loads(CATALOGUE_PATH.read_text(encoding="utf-8"))}

    with pytest.raises(ValueError, match="smut"):
        build_manifest(load_class_labels(classes), slugs, {})


def test_builder_maps_all_notebook_labels_to_catalogue(tmp_path: Path) -> None:
    classes = tmp_path / "clean_classes.json"
    classes.write_text(json.dumps(NOTEBOOK_CLASSES), encoding="utf-8")
    output = tmp_path / "model_manifest.json"

    exit_code = main(
        [
            str(classes),
            "--catalogue", str(CATALOGUE_PATH),
            "--alias", "smut=flag-smut",
            "--output", str(output),
        ]
    )

    assert exit_code == 0
    manifest = ModelManifest.model_validate_json(output.read_text(encoding="utf-8"))
    assert manifest.class_labels == sorted(NOTEBOOK_CLASSES, key=NOTEBOOK_CLASSES.get)
    assert manifest.disease_name_for("black rust") == "black-rust"
    assert manifest.disease_name_for("smut") == "flag-smut"
    assert manifest.disease_name_for("aphid") == "aphid"
    assert manifest.input.width == manifest.input.height == 224
    assert manifest.output_activation == "none"


def test_builder_rejects_non_contiguous_indices(tmp_path: Path) -> None:
    classes = tmp_path / "clean_classes.json"
    classes.write_text(json.dumps({"a": 0, "b": 2}), encoding="utf-8")

    with pytest.raises(ValueError, match="0..N-1"):
        load_class_labels(classes)


def test_model_health_reports_unconfigured_model(client: TestClient) -> None:
    response = client.get("/api/v1/health/model")

    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is False
    assert body["available"] is False
    assert "not configured" in body["reason"]


def test_prediction_response_exposes_error_code_and_updated_at(
    client: TestClient, png_bytes: bytes
) -> None:
    created = client.post(
        "/api/v1/predictions", files={"image": ("leaf.png", png_bytes, "image/png")}
    )
    body = client.get(f"/api/v1/predictions/{created.json()['prediction_id']}").json()

    assert body["status"] == "pending"  # no model configured -> stays pending
    assert body["error_code"] is None
    assert body["updated_at"]
