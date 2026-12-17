# Run after apt cleanup, under the same unprivileged identity as inference.
args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 1L, as.character(getRversion()) == "4.6.1")
lock <- read.delim(args[1], stringsAsFactors = FALSE)
for (i in seq_len(nrow(lock))) {
  name <- lock$Package[i]
  installed <- packageVersion(name)
  expected <- package_version(lock$Version[i])
  if (!isTRUE(installed == expected)) {
    stop("Runtime version mismatch: ", name, " (expected ", lock$Version[i],
         ", got ", as.character(installed), ")")
  }
  loadNamespace(name)
}
stopifnot(packageVersion("randomForestSRC") == package_version("3.9.0"),
          packageVersion("jsonlite") == package_version("2.0.0"))
predictor <- get("predict.rfsrc", envir = asNamespace("randomForestSRC"))
stopifnot(is.function(predictor), "newdata" %in% names(formals(predictor)))
x <- list(times = c(1, 3652.5), probabilities = c(0, 0.1))
roundtrip <- jsonlite::fromJSON(jsonlite::toJSON(x, auto_unbox = TRUE, digits = 16))
stopifnot(identical(roundtrip$times, x$times), identical(roundtrip$probabilities, x$probabilities))
cat("Verified R 4.6.1, all locked namespaces, RSF predict API and JSON serialization.\n")
cat("This package check does not load or train a model.\n")
