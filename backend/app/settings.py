from __future__ import annotations

import os
import shutil
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env", override=False)
MODEL_DIR = Path(os.getenv(
    "PINTIG_RSF_MODEL_DIR",
    str(Path.home() / "Downloads" / "PINTIG_RSF_LOCAL_RESEARCH_HARNESS" / "questionnaire_model"),
)).resolve()
RSCRIPT = os.getenv("PINTIG_RSCRIPT", "Rscript" if os.name != "nt" else r"C:\Program Files\R\R-4.6.1\bin\Rscript.exe")
R_INFERENCE = Path(os.getenv("PINTIG_RSF_INFERENCE_SCRIPT", str(MODEL_DIR / "infer_7p_rsf.R"))).resolve()
MODEL_FILE = Path(os.getenv("PINTIG_RSF_MODEL_FILE", str(MODEL_DIR / "questionnaire_rsf_500.rds"))).resolve()
MODEL_MANIFEST = Path(os.getenv("PINTIG_RSF_MODEL_MANIFEST", str(MODEL_DIR / "research_model_manifest.json"))).resolve()
EXPECTED_MODEL_SHA256 = "6989c1cb6b100cfbfdcb7e05ab930541f31b50ed5f9f1bbb645c0cb1539f766d"
MODEL_VERSION = "FRAMINGHAM-7P-RSF-RESEARCH-20261015"
DATABASE_URL = os.getenv("PINTIG_DATABASE_URL", "")
TOKEN_SECRET = os.getenv("PINTIG_TOKEN_SECRET", "")
INFERENCE_MODE = os.getenv("PINTIG_INFERENCE_MODE", "live").strip().lower()
if INFERENCE_MODE not in {"live", "disabled"}:
    raise RuntimeError("PINTIG_INFERENCE_MODE must be 'live' or 'disabled'.")
FRONTEND_ORIGINS = [x.strip() for x in os.getenv(
    "PINTIG_FRONTEND_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173"
).split(",") if x.strip()]
