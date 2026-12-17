import { useEffect, useState } from "react";
import { S } from "../state/store";

type Band = "Very Low" | "Low" | "Moderate" | "High" | "Very High";
type Prediction = {
  patient_id: number;
  patient_record_number: string;
  prediction_id: number;
  risk10: number;
  risk_band: Band;
};
type Distribution = {
  total: number;
  excluded: number;
  categories: { category: Band; count: number; percentage: number }[];
  predictions: Prediction[];
  classification_version: string;
  research_only: boolean;
  clinical_deployment_authorized: boolean;
};

export function ResearchRiskDistribution() {
  const [data, setData] = useState<Distribution | null>(null);
  const [error, setError] = useState("");
  const token = S.apiAccessToken;
  useEffect(() => {
    setData(null);
    setError("");
    if (!token) return;
    const controller = new AbortController();
    fetch("/api/research/distribution", {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok)
          throw new Error(
            "Research demonstration distribution could not be loaded.",
          );
        return response.json() as Promise<Distribution>;
      })
      .then((value) => {
        const expected = new Set<Band>(["Very Low", "Low", "Moderate", "High", "Very High"]);
        const categoryCounts = new Map<Band, number>();
        for (const row of value.categories) {
          if (!expected.has(row.category) || categoryCounts.has(row.category) || !Number.isInteger(row.count) || row.count < 0)
            throw new Error("The saved research distribution contains invalid category totals.");
          categoryCounts.set(row.category, row.count);
        }
        const predictionCounts = new Map<Band, number>();
        for (const prediction of value.predictions) {
          if (!expected.has(prediction.risk_band) || !Number.isFinite(prediction.risk10) || prediction.risk10 < 0 || prediction.risk10 > 1)
            throw new Error("A saved research prediction failed category or probability validation.");
          predictionCounts.set(prediction.risk_band, (predictionCounts.get(prediction.risk_band) ?? 0) + 1);
        }
        if (categoryCounts.size !== expected.size ||
            [...categoryCounts.values()].reduce((sum, count) => sum + count, 0) !== value.total ||
            value.predictions.length !== value.total ||
            [...expected].some((category) => (categoryCounts.get(category) ?? -1) !== (predictionCounts.get(category) ?? 0)) ||
            value.research_only !== true || value.clinical_deployment_authorized !== false)
          throw new Error("Persisted research counts do not match the saved prediction records.");
        if (!controller.signal.aborted) {
          setData(value);
          setError("");
        }
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted)
          setError(
            reason instanceof Error
              ? reason.message
              : "Research demonstration distribution could not be loaded.",
          );
      });
    return () => controller.abort();
  }, [token]);

  return (
    <section
      className="panel risk-distribution"
      aria-label="Research-only demonstration risk distribution"
      data-testid="research-risk-distribution"
    >
      <div className="distribution-heading">
        <h2>Research Demonstration Distribution</h2>
        <span>{data ? `${data.total} saved predictions` : error ? "Unavailable" : "Loading saved predictions…"}</span>
      </div>
      <p className="research-cig-warning">
        <strong>
          Preliminary Framingham research model — for technical demonstration
          only.
        </strong>{" "}
        Not validated for the Filipino population and not intended for clinical
        decision-making. This distribution uses persisted model predictions and
        is separate from ordinary assessments.
      </p>
      {error && <p role="alert">{error}</p>}
      {data && (
        <>
          <p className="distribution-scope">
            Research-only fictional patients · {data.classification_version} ·
            probability values classified before rounding.
          </p>
          <div
            className="distribution-rows"
            role="group"
            aria-label="Saved research prediction categories"
          >
            {data.categories.map((row) => (
              <div
                key={row.category}
                className={`distribution-row risk-${row.category.toLowerCase().replaceAll(" ", "-")}`}
              >
                <span className="distribution-label">{row.category}</span>
                <span>
                  {row.count} {row.count === 1 ? "prediction" : "predictions"}
                </span>
                <span className="distribution-percent">
                  {row.percentage.toFixed(1)}%
                </span>
                <span className="distribution-track" aria-hidden="true">
                  <span style={{ width: `${row.percentage}%` }} />
                </span>
              </div>
            ))}
          </div>
          <div className="tablewrap">
            <table>
              <thead>
                <tr>
                  <th>Fictional patient</th>
                  <th>Research classification</th>
                  <th>10-year proxy probability</th>
                  <th>Prediction</th>
                </tr>
              </thead>
              <tbody>
                {data.predictions.map((item) => (
                  <tr key={item.prediction_id}>
                    <td>
                      <button
                        className="link"
                        data-act={`openPatient:${item.patient_id}`}
                      >
                        {item.patient_record_number}
                      </button>
                    </td>
                    <td>{item.risk_band}</td>
                    <td>{(item.risk10 * 100).toFixed(2)}%</td>
                    <td>#{item.prediction_id}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!data.total && (
            <p role="status">
              No current-version saved research predictions are available.
            </p>
          )}
          {!!data.excluded && (
            <p className="distribution-exclusions">
              {data.excluded} records excluded because classification provenance
              or research-only metadata could not be verified.
            </p>
          )}
          {data.clinical_deployment_authorized && (
            <p role="alert">Unexpected clinical authorization metadata.</p>
          )}
        </>
      )}
      {!data && !error && (
        <p role="status">Loading persisted research predictions…</p>
      )}
    </section>
  );
}
