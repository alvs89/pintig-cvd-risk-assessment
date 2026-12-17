import { useEffect, useState } from "react";
import { S } from "../state/store";
import { RESEARCH_PREDICTOR_LABELS, verifyResearchCif, type ResearchCif } from "../services/researchCig";
import { band, RISK_BAND_VERSION } from "../utils/risk";

type Saved = { raw: Record<string, unknown>; chart: ResearchCif; id: number };
const pct = (value: number) => `${(value * 100).toFixed(2)}%`;

export function ResearchPredictionHistory({
  patientId,
}: {
  patientId?: number;
}) {
  const [rows, setRows] = useState<Saved[]>([]);
  const [error, setError] = useState("");
  const token = S.apiAccessToken;

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    const query = patientId ? `?patient_id=${patientId}` : "";
    fetch(`/api/research/predictions${query}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok)
          throw new Error("Saved research predictions are unavailable.");
        return response.json() as Promise<Record<string, unknown>[]>;
      })
      .then((data) => {
        if (controller.signal.aborted) return;
        setRows(
          data.flatMap((raw) => {
            const chart = verifyResearchCif(raw);
            return chart &&
              typeof raw.prediction_id === "number" &&
              (!patientId || raw.patient_id === patientId) &&
              typeof raw.predictors === "object" && raw.predictors !== null &&
              raw.risk_band_version === RISK_BAND_VERSION &&
              raw.risk_band === band(chart.risk)
              ? [{ raw, chart, id: raw.prediction_id }]
              : [];
          }),
        );
        setError("");
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted)
          setError(
            reason instanceof Error
              ? reason.message
              : "Saved research predictions are unavailable.",
          );
      });
    return () => controller.abort();
  }, [token, patientId]);

  return (
    <section
      className="panel research-cig"
      aria-label="Research prediction history"
      data-testid="research-prediction-history"
    >
      <div className="eyebrow">
        Preliminary Framingham research model · fictional demonstration only
      </div>
      <h2>
        {patientId
          ? "Saved research prediction"
          : "Research prediction history"}
      </h2>
      <p className="research-cig-warning">
        <strong>For technical demonstration only.</strong> Not validated for
        Filipino participants and not intended for clinical decision-making.
        Separate from ordinary illustrative assessment records.
      </p>
      {error && <p role="alert">{error}</p>}
      {!error && rows.length === 0 && (
        <p className="muted">
          No saved research prediction is available for this patient.
        </p>
      )}
      {rows.map(({ raw, chart, id }) => {
        const max = Math.min(
          1,
          Math.max(0.05, Math.ceil((chart.risk / 0.05) * 1.15) * 0.05),
        );
        const x = (year: number) => 34 + (year / 10) * 572;
        const y = (risk: number) => 190 - (risk / max) * 164;
        const path = chart.points
          .map(
            (point, index) =>
              `${index ? `H ${x(point.year)} V ${y(point.probability)}` : `M ${x(point.year)} ${y(point.probability)}`}`,
          )
          .join(" ");
        return (
          <article key={id} className="research-prediction-history-row">
            <h3>
              {String(raw.patient_record_number ?? "Fictional patient")} ·
              Prediction #{id}
            </h3>
            <p>
              <strong>{pct(chart.risk)}</strong> at 10 years ·{" "}
              {String(raw.risk_band ?? "Unclassified")} ·{" "}
              {String(raw.modelVersion)} · Prediction #{id}
            </p>
            <div
              className="research-cig-plot"
              role="img"
              aria-label={`Saved research cumulative incidence curve. Ten-year probability ${pct(chart.risk)}.`}
            >
              <svg
                viewBox="0 0 640 220"
                preserveAspectRatio="none"
                aria-hidden="true"
              >
                {[0, 0.25, 0.5, 0.75, 1].map((f) => (
                  <line
                    key={f}
                    x1="34"
                    x2="606"
                    y1={190 - f * 164}
                    y2={190 - f * 164}
                    className="research-gridline"
                  />
                ))}
                {[0, 2, 4, 6, 8, 10].map((year) => (
                  <text
                    key={year}
                    x={x(year)}
                    y="211"
                    textAnchor="middle"
                    className="research-cig-axis-label"
                  >
                    {year}
                  </text>
                ))}
                <path d={path} className="research-cif-curve" />
              </svg>
            </div>
            <p className="tiny muted">
              Source: {String(raw.dataset_source)}. Endpoint:
              Framingham-recorded CVD proxy; competing event mapping and saved
              CIF are retained with the model version.
            </p>
            <details><summary>View this prediction's seven-predictor snapshot</summary>
              <dl>{Object.entries(RESEARCH_PREDICTOR_LABELS).map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{String((raw.predictors as Record<string, unknown>)[key])}</dd></div>)}</dl>
              <p className="tiny muted">BMI is derived from recorded height and weight; current smoking is derived from the smoking-status response. Other questionnaire responses are not used by this model.</p>
            </details>
          </article>
        );
      })}
    </section>
  );
}
