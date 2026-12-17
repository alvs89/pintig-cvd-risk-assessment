#!/bin/sh
set -eu
model_file="${PINTIG_RSF_MODEL_FILE:-/var/data/questionnaire_rsf_500.rds}"
inference_mode="${PINTIG_INFERENCE_MODE:-live}"
if [ "$inference_mode" = "live" ]; then
  mkdir -p /var/data
  chown pintig:pintig /var/data
fi
if [ "${1:-serve}" = "serve" ] && [ "$inference_mode" = "live" ] && [ -n "${PINTIG_MODEL_STORAGE_URL:-}" ]; then
  # The private downloader verifies an existing file or repairs a missing or
  # corrupt copy by streaming the two Storage objects and checking the pinned
  # checksum before atomic installation.
  su -s /bin/sh pintig -c 'cd /app && /opt/venv/bin/python -m backend.app.model_provisioning'
fi
if [ "$inference_mode" = "live" ] && [ -f "$model_file" ]; then
  chown pintig:pintig "$model_file"
  chmod 0440 "$model_file"
fi
if [ "${1:-serve}" = "serve" ]; then
  exec su -s /bin/sh pintig -c 'cd /app && /opt/venv/bin/python -m alembic -c alembic.ini upgrade head && if [ "${PINTIG_ENABLE_FICTIONAL_BOOTSTRAP:-0}" = "1" ]; then /opt/venv/bin/python -m backend.app.bootstrap; fi && exec /opt/venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port "${PORT:-10000}" --workers 1 --proxy-headers'
fi
exec su -s /bin/sh pintig -c "cd /app && $*"
