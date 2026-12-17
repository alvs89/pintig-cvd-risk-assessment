from __future__ import annotations

import hashlib
import json
import math
import subprocess
import os
import shutil
from threading import Lock
from functools import lru_cache
from pathlib import Path

from .schemas import PredictorInput
from .settings import EXPECTED_MODEL_SHA256, INFERENCE_MODE, MODEL_FILE, MODEL_MANIFEST, MODEL_VERSION, R_INFERENCE, RSCRIPT

FEATURE_SCHEMA = "PINTIG-FRAMINGHAM-7P-OBSERVED-1.0"
OUTCOME = "First Framingham-recorded CVD event; excludes baseline prior CHD/stroke."
EVENT_MAPPING = {
    "target_event_1": "Framingham recorded CVD (MI, fatal coronary disease and specified strokes)",
    "competing_event_2": "Recorded death before recorded CVD; cause is unverified",
    "event_free_0": "Right-censored before observed target/competing event or administrative horizon",
}


class ModelUnavailable(RuntimeError):
    pass


# One Uvicorn process can serve several synchronous requests concurrently.
# Avoid loading multiple copies of the frozen forest into separate R workers
# on the 512 MiB staging instance. Predictions and model contents are unchanged.
_INFERENCE_LOCK = Lock()


@lru_cache(maxsize=1)
def artifact_status() -> dict:
    if INFERENCE_MODE == "disabled":
        return {
            "available": False, "mode": "disabled", "live_inference_enabled": False,
            "saved_research_results_available": True,
            "reason": "New live RSF predictions are temporarily disabled in this hosted demonstration. Previously saved research results remain available.",
        }
    rscript_available = Path(RSCRIPT).is_file() or shutil.which(RSCRIPT) is not None
    missing = [str(p) for p in (MODEL_FILE, MODEL_MANIFEST, R_INFERENCE) if not p.is_file()]
    if not rscript_available:
        missing.append("Rscript")
    if missing:
        return {"available": False, "mode": "live", "live_inference_enabled": True, "saved_research_results_available": True, "reason": "Research model or Rscript is unavailable.", "missing_count": len(missing)}
    digest = hashlib.sha256()
    with MODEL_FILE.open("rb") as artifact:
        for block in iter(lambda: artifact.read(1024 * 1024), b""):
            digest.update(block)
    actual = digest.hexdigest()
    try:
        manifest = json.loads(MODEL_MANIFEST.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"available": False, "mode": "live", "live_inference_enabled": True, "saved_research_results_available": True, "reason": "Research model manifest is unreadable."}
    valid = actual == EXPECTED_MODEL_SHA256 and manifest.get("version") == MODEL_VERSION and manifest.get("horizon_days") == 3652.5 and manifest.get("predictor_names") == list(PredictorInput.model_fields)
    return {"available": valid, "mode": "live", "live_inference_enabled": True, "saved_research_results_available": True, "model_version": MODEL_VERSION if valid else None, "model_sha256": actual if valid else None, "sha256_verified": valid, "reason": None if valid else "Model checksum or provenance manifest does not match the pinned research release."}


def predict_cif(predictors: PredictorInput) -> dict:
    status = artifact_status()
    if not status["available"]:
        raise ModelUnavailable(status["reason"])
    payload = predictors.model_dump()
    try:
        with _INFERENCE_LOCK:
            run = subprocess.run(
                [shutil.which(RSCRIPT) or RSCRIPT, str(R_INFERENCE)], input=json.dumps(payload, separators=(",", ":")),
                text=True, capture_output=True, cwd=str(MODEL_FILE.parent), timeout=60, check=False,
                env={**os.environ, "PINTIG_RSF_MODEL_FILE": str(MODEL_FILE)},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ModelUnavailable("The local R research inference worker could not complete.") from exc
    if run.returncode != 0:
        raise ModelUnavailable("The local R research inference worker returned an error.")
    try:
        result = json.loads(run.stdout)
    except json.JSONDecodeError as exc:
        raise ModelUnavailable("The R research worker returned invalid JSON.") from exc
    validate_cif(result)
    return result


def validate_cif(result: dict) -> None:
    if not isinstance(result, dict) or result.get("schemaVersion") != "research-7p-cif-v1" or result.get("modelVersion") != MODEL_VERSION or result.get("source") != "local-readonly-randomForestSRC" or result.get("numberOfTrees") != 500 or result.get("endpoint") != "Framingham-recorded CVD; not final PURE major-CVD composite" or result.get("competing") != "Death before recorded CVD; cause of death not verified":
        raise ModelUnavailable("The R response did not match the pinned research endpoint.")
    cif = result.get("cif")
    if not isinstance(cif, dict) or cif.get("timeUnit") != "days" or cif.get("daysPerYear") != 365.25 or cif.get("supportedUntil") != 3652.5 or cif.get("probabilityUnit") != "fraction":
        raise ModelUnavailable("The research CIF has unsupported units or horizon metadata.")
    times, probs = cif.get("times"), cif.get("probabilities")
    if not isinstance(times, list) or not isinstance(probs, list) or len(times) != len(probs) or len(times) < 11 or len(times) > 20000:
        raise ModelUnavailable("The research CIF grid is incomplete.")
    previous_time, previous_prob = 0.0, 0.0
    for time, prob in zip(times, probs):
        if not isinstance(time, (int, float)) or not math.isfinite(time) or time <= previous_time or time > 3652.5:
            raise ModelUnavailable("The research CIF time grid is invalid.")
        if not isinstance(prob, (int, float)) or not math.isfinite(prob) or prob < previous_prob - 1e-12 or prob < 0 or prob > 1:
            raise ModelUnavailable("The research CIF probabilities are not bounded and monotone.")
        previous_time, previous_prob = float(time), float(prob)
    if previous_time != 3652.5 or not isinstance(result.get("risk10"), (int, float)) or abs(float(result["risk10"]) - previous_prob) > 1e-12:
        raise ModelUnavailable("The terminal ten-year risk does not match the supported CIF step.")
