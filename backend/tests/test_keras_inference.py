"""Real Keras inference through the backend (no mocks at the model boundary).

The team's trained weights are not in the repository, so these tests build a
*tiny untrained* Keras model with the same structure as the notebook's
MobileNetV2 head: an input in [0, 1], a ``Lambda`` rescaling to [-1, 1] and a
softmax ``Dense`` layer, saved in the same legacy ``.h5`` format. They verify
the loading path, preprocessing and lifecycle — **not** model accuracy.

Skipped automatically when TensorFlow/Keras is not installed.
"""
from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

keras = pytest.importorskip("keras")
np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.main import create_app  # noqa: E402
from app.ml.model_loader import ModelLoader  # noqa: E402
from app.ml.predictor import CropDiseasePredictor  # noqa: E402

SIZE = 8
LABELS = ["black rust", "healthy", "smut"]
CATALOGUE_NAMES = {"black rust": "black-rust", "smut": "flag-smut"}


def _build_model(path: Path) -> "keras.Model":
    model = keras.Sequential(
        [
            keras.layers.Input(shape=(SIZE, SIZE, 3)),
            keras.layers.Lambda(lambda x: (x * 2.0) - 1.0),
            keras.layers.Flatten(),
            keras.layers.Dense(len(LABELS), activation="softmax"),
        ]
    )
    # Deterministic weights so the expected class is stable.
    kernel, bias = model.layers[-1].get_weights()
    rng = np.random.default_rng(7)
    model.layers[-1].set_weights([rng.normal(size=kernel.shape).astype("float32"), bias])
    model.save(str(path))
    return model


def _image_bytes(seed: int = 3) -> tuple[bytes, "np.ndarray"]:
    rng = np.random.default_rng(seed)
    pixels = rng.integers(0, 256, size=(SIZE, SIZE, 3), dtype=np.uint8)
    buffer = io.BytesIO()
    Image.fromarray(pixels).save(buffer, format="PNG")
    return buffer.getvalue(), pixels


def _write_manifest(path: Path, **overrides) -> None:
    manifest = {
        "artifact_format": "keras_image_classifier",
        "class_labels": LABELS,
        "input": {"width": SIZE, "height": SIZE, "mean": [0, 0, 0], "std": [1, 1, 1]},
        "output_activation": "none",
        "catalogue_names": CATALOGUE_NAMES,
    }
    manifest.update(overrides)
    path.write_text(json.dumps(manifest), encoding="utf-8")


@pytest.fixture()
def model_files(tmp_path: Path) -> tuple[Path, Path, "keras.Model"]:
    artifact = tmp_path / "clean_finetuned_model.h5"
    manifest = tmp_path / "model_manifest.json"
    model = _build_model(artifact)
    _write_manifest(manifest)
    return artifact, manifest, model


def _settings(tmp_path: Path, artifact: Path, manifest: Path) -> Settings:
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'keras.db'}",
        upload_dir=tmp_path / "uploads",
        model_artifact_path=str(artifact),
        model_manifest_path=str(manifest),
        model_device="cpu",
        model_warmup=False,
    )


def test_loader_loads_legacy_h5_with_lambda_layer(tmp_path: Path, model_files) -> None:
    artifact, manifest, _ = model_files
    loader = ModelLoader(_settings(tmp_path, artifact, manifest))

    loaded = loader.load()

    assert loaded is not None, loader.unavailable_reason
    assert loaded.manifest.artifact_format == "keras_image_classifier"


@pytest.mark.asyncio
async def test_prediction_matches_direct_keras_inference(tmp_path: Path, model_files) -> None:
    artifact, manifest, model = model_files
    predictor = CropDiseasePredictor(ModelLoader(_settings(tmp_path, artifact, manifest)))
    image_bytes, pixels = _image_bytes()

    result = await predictor.predict(image_bytes)

    # Same preprocessing as model_development.ipynb: /255, model rescales itself.
    expected = model(pixels[np.newaxis].astype("float32") / 255.0, training=False).numpy()[0]
    expected_label = LABELS[int(np.argmax(expected))]
    assert result.disease_name == CATALOGUE_NAMES.get(expected_label, expected_label)
    assert result.confidence == pytest.approx(float(np.max(expected)), abs=1e-4)


def test_upload_completes_with_real_model(tmp_path: Path, model_files) -> None:
    artifact, manifest, model = model_files
    app = create_app(_settings(tmp_path, artifact, manifest))
    Base.metadata.create_all(app.state.engine)
    image_bytes, pixels = _image_bytes(seed=11)

    try:
        with TestClient(app) as client:
            health = client.get("/api/v1/health/model").json()
            assert health == {"configured": True, "available": True, "reason": None}

            created = client.post(
                "/api/v1/predictions",
                files={"image": ("leaf.png", image_bytes, "image/png")},
            )
            assert created.status_code == 201

            # TestClient runs background tasks before returning the response.
            body = client.get(f"/api/v1/predictions/{created.json()['prediction_id']}").json()
    finally:
        app.state.engine.dispose()

    expected = model(pixels[np.newaxis].astype("float32") / 255.0, training=False).numpy()[0]
    expected_label = LABELS[int(np.argmax(expected))]
    assert body["status"] == "completed"
    assert body["crop"] == "wheat"
    assert body["disease"] == CATALOGUE_NAMES.get(expected_label, expected_label)
    assert body["confidence"] == pytest.approx(float(np.max(expected)), abs=1e-4)
    assert body["error_code"] is None


def test_label_count_mismatch_marks_prediction_failed(tmp_path: Path, model_files) -> None:
    artifact, manifest, _ = model_files
    _write_manifest(manifest, class_labels=["only-one", "two"], catalogue_names={})
    app = create_app(_settings(tmp_path, artifact, manifest))
    Base.metadata.create_all(app.state.engine)
    image_bytes, _ = _image_bytes()

    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/predictions",
                files={"image": ("leaf.png", image_bytes, "image/png")},
            )
            body = client.get(f"/api/v1/predictions/{created.json()['prediction_id']}").json()
    finally:
        app.state.engine.dispose()

    assert body["status"] == "failed"
    assert body["error_code"] == "MODEL_INFERENCE_ERROR"
    assert body["disease"] is None


def test_non_keras_file_is_reported_unavailable(tmp_path: Path) -> None:
    artifact = tmp_path / "model.bin"
    artifact.write_bytes(b"not a model")
    manifest = tmp_path / "model_manifest.json"
    _write_manifest(manifest)

    loader = ModelLoader(_settings(tmp_path, artifact, manifest))

    assert loader.load() is None
    assert ".h5" in loader.unavailable_reason
