"""Checks for the provenance manifest produced by the OpenF1 converter."""
from hashlib import sha256
import json
from pathlib import Path


def audit_manifest(path, inputs=()):
    """Validate required provenance fields and optionally verify input hashes."""
    manifest = json.loads(Path(path).read_text(encoding="utf8"))
    required = ("source", "converted_utc", "provider", "rights", "base_queries", "input_sha256")
    missing = [key for key in required if key not in manifest]
    if missing:
        raise ValueError("manifest missing: " + ", ".join(missing))
    if not isinstance(manifest["base_queries"], list) or not manifest["base_queries"]:
        raise ValueError("manifest must contain at least one source query")
    actual = {}
    for name, file in inputs:
        digest = sha256(Path(file).read_bytes()).hexdigest()
        expected = manifest["input_sha256"].get(name)
        actual[name] = digest
        if expected != digest:
            raise ValueError(f"sha256 mismatch for {name}")
    return {"source": manifest["source"], "provider": manifest["provider"],
            "rights": manifest["rights"], "verified_inputs": actual,
            "missing_duration": manifest.get("missing_duration", [])}
