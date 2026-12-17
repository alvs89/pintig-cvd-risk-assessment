# Staging R runtime provisioning

## Failure analysis

The old build installed dependencies from a moving CRAN mirror, then requested
`jsonlite_2.0.0.tar.gz` under `Archive/jsonlite`. Version 2.0.0 is still the
current CRAN release: its current source is
`https://cran.r-project.org/src/contrib/jsonlite_2.0.0.tar.gz`, not that archive
location. This URL was downloaded and its DESCRIPTION checked during the audit.

The earliest reported dependency failure is `rmarkdown`; `htmlwidgets`,
`visNetwork`, `DiagrammeR` and `randomForestSRC` fail downstream. The supplied
log excerpts do not include the original configure/compiler error, so they
alone cannot prove the first failing package. The source audit identified an
earlier missing prerequisite in its dependency graph:

`fs -> sass -> bslib -> rmarkdown -> htmlwidgets -> DiagrammeR -> randomForestSRC`

`fs` 2.1.0's configure script requires system libuv headers (found through
pkg-config) or an explicit bundled-libuv build with CMake. The old Dockerfile
supplied neither libuv development headers nor CMake. New provisioning supplies
`libuv1-dev`, `pkg-config`, and CMake. Other audited native dependencies include
ICU for `stringi`, and Fortran, XML and GLPK for `igraph`/`Matrix`. Pandoc is
provided for rmarkdown. Rocker R also ships a `tcltk` shared object, so the
`libtcl8.6` and `libtk8.6` runtime packages are installed and retained for a
complete ELF dependency check; no TeX, browser, or Suggested-package closure is installed.

`install.packages()` can warn about failed package installs yet let R exit zero.
The old chained shell commands therefore continued past earlier failures. The
new installer explicitly checks each CMD INSTALL exit status and stops before
attempting any dependent package.

## Reproducibility and compatibility

- R remains **4.6.1**; randomForestSRC remains **3.9.0**; jsonlite remains **2.0.0**.
- Source repository: `https://packagemanager.posit.co/cran/2026-10-15`.
  Both exact required versions exist in this snapshot. Its jsonlite source is
  `/src/contrib/jsonlite_2.0.0.tar.gz`, avoiding the erroneous Archive path.
- `backend/deployment/r-packages.lock` records the 65-package Depends/Imports/
  LinkingTo closure, explicit versions, dependency order and SHA-256 per archive.
  All 65 source URLs were downloaded; embedded versions and hashes were checked.
  No package source archives are committed. Installation has no moving-mirror
  fallback and never resolves Suggested dependencies or uses install-time updates.
- `install_r_dependencies.R` verifies archive hashes before installation, checks
  process status and installed versions, and builds serially (`MAKEFLAGS=-j1`).
  CMD INSTALL's package load checks remain enabled. Downloads have bounded retries.
- `verify_r_runtime.R` checks every locked version and loads every namespace
  after cleanup as the unprivileged runtime user. It checks the genuine RSF
  predict API and JSON serialization without training or embedding any model.
- This pins the R dependency closure, not every byte of the whole image.
  Docker release tags, apt repositories and Python's existing version ranges
  remain separate sources of change. Python's resolver is checked with pip check.

The frozen model, its checksum, manifest, inference procedure, questionnaire and
scoring rules are unchanged. Storage continues to provision the same two private
chunks with checksum verification at startup. No credentials are needed to build.

## Native runtime checks

Before apt autoremove, `verify_shared_libraries.py --retain` traverses the linked
dependencies of installed R and Python ELF objects and marks their owning Debian
packages as manually installed. This retains ICU, GLPK, libuv, libgomp, Fortran,
BLAS/LAPACK, XML, TLS and other actual linked runtime libraries without relying
on distro-specific library version names. It reruns ldd after cleanup and refuses
unresolved libraries. R namespace loads and Python native imports are also checked
after cleanup. `libgomp1` and `libpq5` remain explicit runtime installs.

`.gitattributes` enforces LF for Linux shell entrypoints. The existing entrypoint
already has LF in Git; the rule prevents later Windows newline regressions.

The Docker runtime keeps one Uvicorn process and one thread per numerical runtime.
An inference lock serializes R subprocesses within that process so concurrent
requests cannot load multiple forests at once. Outputs are unchanged; requests
may wait for the previous inference. Do not set WEB_CONCURRENCY or add Uvicorn
workers on the Free instance. A single inference still needs measured validation
under the 512 MiB cgroup; compressed model size does not establish peak RAM.

## Verification commands

Offline installer failure-path tests (no installations):

```sh
Rscript --vanilla backend/tests/test_r_installer.R
```

A GitHub Actions workflow, `.github/workflows/verify-staging-docker.yml`, runs
on pushes to `deployment-staging` and can also be dispatched manually after the
workflow exists on the repository's default branch. It builds the complete
`linux/amd64` image, then checks package loading, native libraries, port binding,
frontend serving and fail-closed readiness as `pintig`, with a 512 MiB memory
limit. Its private runtime job provisions the existing model from Supabase,
checks the real frozen model checksum and individualized CIFs, runs the research
API regression suite against fictional records in in-memory SQLite, measures
cgroup peak memory, and makes only a read-only `SELECT 1` against the configured
database. It does not run migrations or write to hosted database records.

Before triggering this workflow, configure these six GitHub **Environment**
secrets under `Settings -> Environments -> staging-runtime-verification`:
`PINTIG_MODEL_STORAGE_URL`, `PINTIG_MODEL_STORAGE_ANON_KEY`,
`PINTIG_MODEL_STORAGE_EMAIL`, `PINTIG_MODEL_STORAGE_PASSWORD`,
`PINTIG_MODEL_STORAGE_BUCKET`, and `PINTIG_DATABASE_URL`. Use the staging
project and a dedicated Auth user restricted by Storage RLS to read the two
model chunks. The database credential is used only for a TLS `SELECT 1`; the
workflow does not migrate or mutate it. Do not put secrets in repository files,
workflow logs, or command output. The build itself needs no secrets and never
publishes an image.

Render auto-deploys this branch, so a branch push starts Render and GitHub
verification concurrently. Pause staging auto-deploy in Render before pushing
the verification change; resume it only after the complete GitHub workflow has
passed and its genuine inference memory result is below 512 MiB. A passing
workflow is a prerequisite, not a guarantee of Render startup, migration,
health-check, or cold-start success. The workflow still must pass before
staging can be called verified.

On an authorized Linux Docker host:

```sh
docker build --progress=plain -t pintig-staging:verify .
docker run --rm --network=none --memory=512m --memory-swap=512m --user pintig --entrypoint Rscript pintig-staging:verify --vanilla /opt/pintig-r/verify_r_runtime.R /opt/pintig-r/r-packages.lock
```

To verify the actual frozen model privately, mount its existing verified RDS
read-only; never upload it to GitHub or include it in the build context:

```sh
docker run --rm --network=none --memory=512m --memory-swap=512m --user pintig --mount type=bind,source=/absolute/private/questionnaire_rsf_500.rds,target=/var/data/questionnaire_rsf_500.rds,readonly --entrypoint python pintig-staging:verify -m backend.deployment.verify_frozen_inference
```

The mount must be readable by UID 10001. The offline checker runs three genuine
predictions for two fictional profiles, verifies deterministic repetition and
valid individualized CIFs through the existing backend validator, checks the
model SHA-256 before/after, and reports cgroup peak memory where available.
It does not train, modify a model or connect to a database or Supabase.

Local Windows R verified genuine inference with randomForestSRC 3.9.0 and
jsonlite 2.0.0. This does not validate the new Linux installation or its RAM use.
Docker/Podman are unavailable and WSL is not installed locally. A complete Linux
build, post-cleanup runtime checks and frozen-model inference under the 512 MiB
limit remain required before declaring staging ready. Hosted readiness, private
storage authorization, database TLS/migrations and cold-start timing are also
separate later checks, with no service or database changes made by this work.

Sources: [CRAN jsonlite](https://cran.r-project.org/web/packages/jsonlite/index.html),
[fs sources](https://github.com/r-lib/fs),
[igraph Linux prerequisites](https://r.igraph.org/articles/installation-troubleshooting.html),
[Posit fixed snapshot](https://packagemanager.posit.co/cran/2026-10-15).
