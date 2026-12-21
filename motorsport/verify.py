"""Detect accidental changes to local OpenF1 output files against a trusted manifest."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


def verify(folder, *, inputs=None):
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
    if not isinstance(manifest, dict) or not isinstance(manifest.get("input_sha256"), dict):
        raise ValueError("invalid manifest")
    if inputs is not None:
        digests = manifest["input_sha256"]
        if "laps" not in digests or set(digests) != set(inputs):
            raise ValueError("supply exactly the raw inputs listed in input_sha256")
        for name, path in inputs.items():
            if sha256(Path(path).read_bytes()).hexdigest() != digests[name]:
                raise ValueError(f"raw {name} differs from the conversion manifest")
    expected = {"review.json", "batch.json"}
    if "car_data" in manifest["input_sha256"]:
        expected.add("session.csv")
    elif (folder / "session.csv").exists():
        raise ValueError("unexpected session.csv")
    digests = manifest.get("output_sha256")
    if not isinstance(digests, dict) or set(digests) != expected:
        raise ValueError("missing or unexpected output digests")
    for name in sorted(expected):
        if sha256((folder / name).read_bytes()).hexdigest() != digests[name]:
            raise ValueError(f"{name} differs from the conversion manifest")
    return sorted(expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    for name in ("laps", "stints", "weather", "pit", "car_data"):
        parser.add_argument("--" + name.replace("_", "-"), type=Path)
    args = vars(parser.parse_args())
    folder = args.pop("folder")
    inputs = {k:v for k, v in args.items() if v is not None}
    try:
        print("Verified", ", ".join(verify(folder, inputs=inputs or None) + sorted(inputs)))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
