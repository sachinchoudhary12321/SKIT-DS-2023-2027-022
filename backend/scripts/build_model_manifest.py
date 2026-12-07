"""Build the backend model manifest from the training notebook's outputs.

``model_development.ipynb`` saves two files next to the trained model:

* ``clean_finetuned_model.h5`` — the Keras MobileNetV2 classifier
* ``clean_classes.json``       — ``{"<class label>": <output index>, ...}``

This script turns ``clean_classes.json`` into the manifest the backend reads
(``MODEL_MANIFEST_PATH``). It also maps every model label to a slug in the
disease catalogue so predictions link to disease information and
recommendations. A label that matches no catalogue slug is an error unless an
explicit ``--alias label=slug`` is given — nothing is guessed silently.

Usage (from ``backend/``):
    python -m scripts.build_model_manifest path/to/clean_classes.json \
        --catalogue data/wheat_diseases.json \
        --alias smut=flag-smut \
        --output path/to/model_manifest.json

Preprocessing values default to the notebook pipeline: 224x224 bilinear
resize, pixels scaled to [0, 1] (mean 0 / std 1; the model's own Lambda layer
rescales to [-1, 1]) and a softmax head (``output_activation = "none"``).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from app.ml.model_loader import SUPPORTED_ARTIFACT_FORMATS, ModelManifest


def slugify(label: str) -> str:
    """'Black Rust' / 'black_rust' -> 'black-rust'."""
    return re.sub(r"[\s_]+", "-", label.strip().lower())


def load_class_labels(path: Path) -> list[str]:
    """Return labels ordered by model output index from ``clean_classes.json``."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        labels = raw
    elif isinstance(raw, dict):
        if not all(isinstance(index, int) for index in raw.values()):
            raise ValueError("class mapping values must be integer output indices")
        indices = sorted(raw.values())
        if indices != list(range(len(raw))):
            raise ValueError("class indices must be exactly 0..N-1")
        labels = sorted(raw, key=lambda label: raw[label])
    else:
        raise ValueError("class mapping must be a JSON object or array")

    if not labels or not all(isinstance(label, str) and label.strip() for label in labels):
        raise ValueError("class labels must be non-empty strings")
    return [label.strip() for label in labels]


def load_catalogue_slugs(path: Path) -> set[str]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("catalogue root must be a JSON array")
    return {str(item["name"]).strip().lower() for item in raw if isinstance(item, dict) and item.get("name")}


def parse_aliases(values: list[str]) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for value in values:
        label, sep, slug = value.partition("=")
        if not sep or not label.strip() or not slug.strip():
            raise ValueError(f"invalid --alias '{value}', expected label=slug")
        aliases[label.strip().lower()] = slug.strip().lower()
    return aliases


def build_manifest(
    class_labels: list[str],
    catalogue_slugs: set[str],
    aliases: dict[str, str],
    *,
    artifact_format: str = "keras_image_classifier",
    width: int = 224,
    height: int = 224,
) -> dict[str, Any]:
    catalogue_names: dict[str, str] = {}
    unmatched: list[str] = []

    for label in class_labels:
        slug = aliases.get(label.lower()) or slugify(label)
        if slug not in catalogue_slugs:
            unmatched.append(label)
            continue
        if slug != label:
            catalogue_names[label] = slug

    if unmatched:
        raise ValueError(
            "no catalogue entry for model label(s): "
            + ", ".join(sorted(unmatched))
            + ". Add --alias label=slug after confirming the correct disease."
        )

    manifest = {
        "artifact_format": artifact_format,
        "class_labels": class_labels,
        "input": {
            "width": width,
            "height": height,
            "mean": [0.0, 0.0, 0.0],
            "std": [1.0, 1.0, 1.0],
        },
        "output_activation": "none",
        "catalogue_names": catalogue_names,
    }
    ModelManifest.model_validate(manifest)  # fail early on anything invalid
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("classes", type=Path, help="clean_classes.json from the notebook")
    parser.add_argument("--catalogue", type=Path, default=Path("data/wheat_diseases.json"))
    parser.add_argument("--alias", action="append", default=[], help="label=catalogue-slug")
    parser.add_argument(
        "--format",
        dest="artifact_format",
        choices=SUPPORTED_ARTIFACT_FORMATS,
        default="keras_image_classifier",
    )
    parser.add_argument("--width", type=int, default=224)
    parser.add_argument("--height", type=int, default=224)
    parser.add_argument("--output", type=Path, help="write here instead of stdout")
    args = parser.parse_args(argv)

    try:
        manifest = build_manifest(
            load_class_labels(args.classes),
            load_catalogue_slugs(args.catalogue),
            parse_aliases(args.alias),
            artifact_format=args.artifact_format,
            width=args.width,
            height=args.height,
        )
    except (OSError, ValueError, KeyError) as exc:
        print(f"Could not build manifest: {exc}", file=sys.stderr)
        return 2

    text = json.dumps(manifest, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
        print(f"Wrote {args.output} ({len(manifest['class_labels'])} classes).")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
