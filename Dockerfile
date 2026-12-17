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
    PINTIG_FRONTEND_DIST=/app/frontend \
    PINTIG_RSF_INFERENCE_SCRIPT=/app/backend/deployment/infer_7p_rsf.R \
    PINTIG_RSF_MODEL_MANIFEST=/app/backend/deployment/research_model_manifest.json \
    PINTIG_RSF_MODEL_FILE=/var/data/questionnaire_rsf_500.rds
WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates build-essential libcurl4-openssl-dev libssl-dev libxml2-dev \
      libpq5 libpq-dev libgomp1 python3 python3-pip python3-venv \
    && Rscript -e 'install.packages(c("Rcpp", "data.tree", "DiagrammeR"), repos="https://cloud.r-project.org")' \
    && Rscript -e 'install.packages("https://cran.r-project.org/src/contrib/Archive/jsonlite/jsonlite_2.0.0.tar.gz", repos=NULL, type="source")' \
    && Rscript -e 'install.packages("https://cran.r-project.org/src/contrib/Archive/randomForestSRC/randomForestSRC_3.9.0.tar.gz", repos=NULL, type="source")' \
    && Rscript -e 'stopifnot(as.character(packageVersion("randomForestSRC")) == "3.9.0", as.character(packageVersion("jsonlite")) == "2.0.0")' \
    && apt-mark manual libgomp1 \
    && python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r /app/backend/requirements.txt \
    && useradd --create-home --shell /bin/bash --uid 10001 pintig \
    && mkdir -p /home/pintig/.ssh \
    && chown -R pintig:pintig /home/pintig \
    && chmod 0700 /home/pintig/.ssh \
    && apt-get purge -y --auto-remove build-essential libpq-dev libcurl4-openssl-dev libssl-dev libxml2-dev \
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
