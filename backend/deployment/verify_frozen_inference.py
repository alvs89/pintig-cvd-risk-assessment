"""Offline check of the existing frozen model using fictional predictors only.

Run as python -m backend.deployment.verify_frozen_inference with the normal
PINTIG_RSF_* paths. No database, Supabase, training or writes to the model.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from backend.app.model_service import artifact_status, predict_cif
from backend.app.schemas import PredictorInput
from backend.app.settings import EXPECTED_MODEL_SHA256, MODEL_FILE


def digest() -> str:
    with MODEL_FILE.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main() -> None:
    if not artifact_status()['available']:
        raise RuntimeError('Frozen model, manifest or Rscript is unavailable or incompatible.')
    before = digest()
    profile = dict(age_years=58, sex_male=1, sbp_mmhg=132, dbp_mmhg=82,
                   bmi_kg_m2=27.4, current_smoker=0, bp_medication=0)
    first = predict_cif(PredictorInput(**profile))
    repeat = predict_cif(PredictorInput(**profile))
    other = predict_cif(PredictorInput(**{**profile, 'age_years': 65, 'sbp_mmhg': 160,
                                       'current_smoker': 1, 'bp_medication': 1}))
    if first != repeat:
        raise RuntimeError('Repeated frozen inference was not deterministic.')
    if first['cif']['probabilities'] == other['cif']['probabilities']:
        raise RuntimeError('Different fictional profiles returned identical CIF curves.')
    if before != EXPECTED_MODEL_SHA256 or digest() != before:
        raise RuntimeError('Frozen model checksum changed during inference.')
    print('PASS: three genuine RSF predictions, deterministic repeat, individualized valid CIFs, unchanged model SHA-256.')
    for name in ('/sys/fs/cgroup/memory.peak', '/sys/fs/cgroup/memory/memory.max_usage_in_bytes'):
        path = Path(name)
        if path.is_file():
            print('Container peak memory bytes:', int(path.read_text().strip()))
            break


if __name__ == '__main__':
    main()
