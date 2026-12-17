# Build the existing React/Vite application without including the private model.
FROM node:22-bookworm-slim AS frontend-build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src
COPY public ./public
RUN npm run build

# Keep the frozen RDS outside the image; deploy it only to an authorized
# persistent runtime volume. R/randomForestSRC versions match local training.
FROM rocker/r-ver:4.6.1
ENV DEBIAN_FRONTEND=noninteractive \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONUNBUFFERED=1 \
    PINTIG_RSCRIPT=/usr/local/bin/Rscript \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    R_LIBS_SITE=/opt/pintig-r/library \
    PINTIG_FRONTEND_DIST=/app/frontend \
    PINTIG_RSF_INFERENCE_SCRIPT=/app/backend/deployment/infer_7p_rsf.R \
    PINTIG_RSF_MODEL_MANIFEST=/app/backend/deployment/research_model_manifest.json \
    PINTIG_RSF_MODEL_FILE=/var/data/questionnaire_rsf_500.rds
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates build-essential cmake gfortran pkg-config pandoc \
      libcurl4-openssl-dev libssl-dev libxml2-dev libicu-dev libglpk-dev libuv1-dev \
      libtcl8.6 libtk8.6 libpq5 libpq-dev libgomp1 python3 python3-pip python3-venv \
    && rm -rf /var/lib/apt/lists/*

# Keep the costly, pinned R source build independent from Python, verification,
# and application files so changes in those later layers reuse this cache.
COPY backend/deployment/install_r_dependencies.R backend/deployment/r-packages.lock /opt/pintig-r/
RUN Rscript --vanilla /opt/pintig-r/install_r_dependencies.R /opt/pintig-r/r-packages.lock /opt/pintig-r/library

COPY backend/requirements.lock /app/backend/requirements.lock
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r /app/backend/requirements.lock \
    && /opt/venv/bin/pip check

RUN apt-mark manual libgomp1 \
    && useradd --create-home --shell /bin/bash --uid 10001 pintig \
    && mkdir -p /var/data \
    && mkdir -p /home/pintig/.ssh \
    && chown -R pintig:pintig /home/pintig /var/data \
    && chmod 0700 /home/pintig/.ssh

# Verification edits invalidate only this layer and later layers, never R/Python installation.
COPY backend/deployment/verify_shared_libraries.py backend/deployment/verify_r_runtime.R /opt/pintig-r/
RUN /opt/venv/bin/python /opt/pintig-r/verify_shared_libraries.py --retain \
    && apt-get purge -y --auto-remove build-essential cmake gfortran pkg-config \
         libpq-dev libcurl4-openssl-dev libssl-dev libxml2-dev libicu-dev libglpk-dev libuv1-dev \
    && /opt/venv/bin/python /opt/pintig-r/verify_shared_libraries.py \
    && su -s /bin/sh pintig -c 'Rscript --vanilla /opt/pintig-r/verify_r_runtime.R /opt/pintig-r/r-packages.lock' \
    && /opt/venv/bin/python -c 'import ssl, fastapi, uvicorn, sqlalchemy, psycopg, alembic, pydantic' \
    && rm -rf /var/lib/apt/lists/* /root/.cache
ENV PATH="/opt/venv/bin:${PATH}"
COPY backend/app ./backend/app
COPY backend/deployment ./backend/deployment
COPY backend/migrations ./backend/migrations
COPY alembic.ini ./alembic.ini
COPY --from=frontend-build /web/dist ./frontend
COPY docker-entrypoint.sh ./docker-entrypoint.sh
RUN chmod 0755 /app/docker-entrypoint.sh
EXPOSE 10000
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["serve"]
