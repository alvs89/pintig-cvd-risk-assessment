# Exercise installer failure handling offline. No R packages are installed.
installer <- "backend/deployment/install_r_dependencies.R"
run_case <- function(mode) {
  work <- tempfile("pintig-installer-test-")
  dir.create(work)
  on.exit(unlink(work, recursive = TRUE))
  lock <- file.path(work, "lock")
  writeLines(c("Package\tVersion\tSHA256\tDependencies",
               paste0("first\t1.0.0\t", strrep("a", 64), "\t"),
               paste0("second\t1.0.0\t", strrep("b", 64), "\tfirst")), lock)
  scope <- new.env(parent = globalenv())
  scope$commandArgs <- function(...) c(lock, file.path(work, "library"))
  scope$getRversion <- function() package_version("4.6.1")
  downloads <- 0L
  installs <- 0L
  scope$Sys.sleep <- function(...) invisible(NULL)
  scope$download.file <- function(url, destfile, ...) {
    downloads <<- downloads + 1L
    if (mode == "download") stop("Offline download failure")
    writeLines("synthetic archive", destfile)
    0L
  }
  scope$system2 <- function(command, ...) {
    if (command == "sha256sum") return(paste0(strrep(if (mode == "checksum") "f" else "a", 64), "  archive"))
    installs <<- installs + 1L
    if (mode == "version") return(0L)
    23L
  }
  scope$packageVersion <- function(...) package_version("999.0.0")
  outcome <- tryCatch({ sys.source(installer, envir = scope); "unexpected success" }, error = conditionMessage)
  if (mode == "install") stopifnot(grepl("Dependency installation failed: first", outcome), installs == 1L, downloads == 1L)
  if (mode == "checksum") stopifnot(grepl("SHA-256 mismatch: first", outcome), installs == 0L, downloads == 1L)
  if (mode == "download") stopifnot(grepl("Source download failed: first", outcome), installs == 0L, downloads == 3L)
  if (mode == "version") stopifnot(grepl("Installed version mismatch: first", outcome), installs == 1L, downloads == 1L)
}
for (mode in c("install", "checksum", "download", "version")) run_case(mode)
cat("PASS: installer stops on failed installation, bad checksum, exhausted download retries, or incorrect installed version.\n")
