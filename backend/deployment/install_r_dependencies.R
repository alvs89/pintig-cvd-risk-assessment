# Install only the reviewed runtime closure, in dependency order, from a fixed
# snapshot. Every source archive is authenticated against the committed SHA-256.
# No model, training data, Suggested packages or moving CRAN mirror is involved.
args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 2L, as.character(getRversion()) == "4.6.1")
lock <- read.delim(args[1], stringsAsFactors = FALSE, check.names = FALSE)
lib <- args[2]
dir.create(lib, recursive = TRUE, showWarnings = FALSE)
.libPaths(c(lib, .libPaths()))
options(timeout = 300, download.file.method = "libcurl")
Sys.setenv(MAKEFLAGS = "-j1")
repo <- "https://packagemanager.posit.co/cran/2026-10-15/src/contrib"
cache <- tempfile("pintig-r-sources-")
dir.create(cache)
for (i in seq_len(nrow(lock))) {
  name <- lock$Package[i]
  version <- lock$Version[i]
  archive <- file.path(cache, paste0(name, "_", version, ".tar.gz"))
  message("Installing locked dependency ", name, " ", version)
  downloaded <- FALSE
  for (attempt in seq_len(3L)) {
    downloaded <- tryCatch({
      status <- download.file(paste0(repo, "/", basename(archive)), archive, mode = "wb", quiet = TRUE)
      identical(status, 0L)
    }, error = function(e) FALSE)
    if (downloaded) break
    Sys.sleep(attempt)
  }
  if (!downloaded) stop("Source download failed: ", name)
  checksum <- system2("sha256sum", shQuote(archive), stdout = TRUE)
  if (!is.null(attr(checksum, "status")) || length(checksum) != 1L ||
      !identical(strsplit(checksum, "[[:space:]]+")[[1]][1], lock$SHA256[i])) {
    stop("Source SHA-256 mismatch: ", name)
  }
  # Unlike install.packages(), CMD INSTALL returns a nonzero process status
  # for a failed dependency. Do not proceed to its dependents after a failure.
  status <- system2(file.path(R.home("bin"), "R"), c(
    "CMD", "INSTALL", "--no-multiarch", paste0("--library=", shQuote(lib)), shQuote(archive)
  ))
  if (status != 0L) stop("Dependency installation failed: ", name, " (exit ", status, ")")
  installed <- packageVersion(name, lib.loc = lib)
  expected <- package_version(version)
  # R normalizes hyphenated DESCRIPTION versions (for example 0.1-6) to
  # dotted numeric versions (0.1.6). Compare version objects, not their text.
  if (!isTRUE(installed == expected)) {
    stop("Installed version mismatch: ", name, " (expected ", version,
         ", got ", as.character(installed), ")")
  }
  # A separate R process avoids keeping old namespaces loaded while installing
  # later packages that depend on them. CMD INSTALL already performs test loads.
  unlink(archive)
}
unlink(cache, recursive = TRUE)
message("All ", nrow(lock), " locked R packages installed successfully.")
