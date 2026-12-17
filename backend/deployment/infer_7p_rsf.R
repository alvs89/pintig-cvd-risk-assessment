# Runtime-compatible copy of the verified seven-predictor inference procedure.
# The frozen RDS artifact is provisioned separately and is never modified here.
suppressPackageStartupMessages(library(randomForestSRC))
suppressPackageStartupMessages(library(jsonlite))
fields <- c("age_years", "sex_male", "sbp_mmhg", "dbp_mmhg", "bmi_kg_m2", "current_smoker", "bp_medication")
fail <- function(message) { write(message, stderr()); quit(status = 2) }
payload <- tryCatch(fromJSON(file("stdin"), simplifyVector = FALSE), error = function(e) fail("Invalid input JSON"))
if (!is.list(payload) || !identical(sort(names(payload)), sort(fields))) fail("Exact seven numeric predictors required")
x <- sapply(fields, function(field) {
  value <- payload[[field]]
  if (!is.numeric(value) || length(value) != 1L || !is.finite(value)) fail(paste("Invalid predictor", field))
  as.numeric(value)
})
lower <- c(35, 0, 70, 40, 12, 0, 0)
upper <- c(70, 1, 260, 160, 65, 1, 1)
if (any(x < lower | x > upper) || x["sbp_mmhg"] <= x["dbp_mmhg"] ||
    any(!(x[c("sex_male", "current_smoker", "bp_medication")] %in% c(0, 1)))) fail("Outside prototype eligibility or measurement limits")
model_file <- Sys.getenv("PINTIG_RSF_MODEL_FILE", unset = "")
if (!nzchar(model_file) || !file.exists(model_file)) fail("Missing separately provisioned research model")
forest <- readRDS(model_file)
nd <- as.data.frame(as.list(x))
pr <- predict(forest, newdata = nd)
t <- as.numeric(pr$time.interest)
cif <- as.numeric(pr$cif[1, , 1])
if (length(t) < 20 || length(t) != length(cif) || max(t) > 3652.5 ||
    any(!is.finite(t)) || any(diff(t) <= 0) || any(!is.finite(cif)) ||
    any(cif < 0 | cif > 1) || any(diff(cif) < -1e-10)) fail("Frozen inference returned invalid CIF grid")
tau <- 3652.5
if (t[length(t)] < tau) {
  t <- c(t, tau)
  cif <- c(cif, cif[length(cif)])
}
res <- list(
  schemaVersion = "research-7p-cif-v1",
  modelVersion = "FRAMINGHAM-7P-RSF-RESEARCH-20261015",
  source = "local-readonly-randomForestSRC",
  endpoint = "Framingham-recorded CVD; not final PURE major-CVD composite",
  competing = "Death before recorded CVD; cause of death not verified",
  risk10 = cif[length(cif)],
  cif = list(times = t, probabilities = cif, timeUnit = "days", daysPerYear = 365.25,
             supportedUntil = tau, probabilityUnit = "fraction"),
  numberOfTrees = 500L
)
cat(toJSON(res, auto_unbox = TRUE, digits = 16, na = "null"))
