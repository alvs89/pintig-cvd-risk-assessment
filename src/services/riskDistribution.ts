import type { AssessmentRecord, RiskBand } from "../types/domain";
import {
  band,
  LEGACY_RISK_BAND_VERSION,
  legacyBand,
  RISK_BAND_VERSION,
} from "../utils/risk";

export const DISTRIBUTION_CATEGORIES: readonly RiskBand[] = [
  "Very Low",
  "Low",
  "Moderate",
  "High",
  "Very High",
];
type DistributionRecord = Pick<
  AssessmentRecord,
  "risk" | "band" | "riskBandVersion"
>;
/** Legacy records are validated with their original bands, then grouped by the
 * selected five-tier reference for this distribution. Stored records are unchanged.
 * Unknown rule versions are excluded, never silently reclassified.
 */
export function riskDistribution(records: readonly DistributionRecord[]) {
  const counts: Record<RiskBand, number> = {
    "Very Low": 0,
    Low: 0,
    Moderate: 0,
    High: 0,
    "Very High": 0,
  };
  let excluded = 0;
  for (const record of records) {
    const isLegacy =
      record?.riskBandVersion === LEGACY_RISK_BAND_VERSION ||
      record?.riskBandVersion === undefined;
    if (
      !record ||
      typeof record.risk !== "number" ||
      !Number.isFinite(record.risk) ||
      record.risk < 0 ||
      record.risk > 1 ||
      (record.riskBandVersion !== undefined &&
        record.riskBandVersion !== RISK_BAND_VERSION &&
        record.riskBandVersion !== LEGACY_RISK_BAND_VERSION) ||
      (isLegacy
        ? legacyBand(record.risk) !== record.band
        : band(record.risk) !== record.band)
    ) {
      excluded++;
      continue;
    }
    counts[band(record.risk)]++;
  }
  const total = records.length - excluded;
  return {
    total,
    excluded,
    categories: DISTRIBUTION_CATEGORIES.map((category) => ({
      category,
      count: counts[category],
      percentage: total ? (counts[category] / total) * 100 : 0,
    })),
  };
}
