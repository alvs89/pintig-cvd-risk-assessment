import { useEffect, useId, useState } from "react";
import type { AssessmentRecord, RiskBand } from "../types/domain";
import { riskDistribution } from "../services/riskDistribution";
import { P, S } from "../state/store";
import { band } from "../utils/risk";

const BANDS: readonly RiskBand[] = ["Very Low", "Low", "Moderate", "High", "Very High"];
type Prediction = {
  patient_id: number;
  patient_record_number: string;
  prediction_id: number;
  risk10: number;
  risk_band: RiskBand;
};
type ResearchDistribution = {
  total: number;
  excluded: number;
  categories: { category: RiskBand; count: number; percentage: number }[];
  predictions: Prediction[];
  classification_version: string;
  research_only: boolean;
  clinical_deployment_authorized: boolean;
};

function bandsMarkup(
  rows: { category: RiskBand; count: number; percentage: number }[],
  selected: RiskBand | null,
  setSelected: (band: RiskBand | null) => void,
  unit: string,
) {
  return (
    <div className="distribution-rows" role="group" aria-label={`${unit} by risk category`}>
      {rows.map((row) => (
        <button
          key={row.category}
          type="button"
          className={`distribution-row risk-${row.category.toLowerCase().replaceAll(" ", "-")}`}
          aria-pressed={selected === row.category}
          onClick={() => setSelected(selected === row.category ? null : row.category)}
        >
          <span className="distribution-label">{row.category}</span>
          <span>{row.count} {row.count === 1 ? unit : `${unit}s`}</span>
          <span className="distribution-percent">{row.percentage.toFixed(1)}%</span>
          <span className="distribution-track" aria-hidden="true"><span style={{ width: `${row.percentage}%` }} /></span>
        </button>
      ))}
    </div>
  );
}

export function DashboardRiskDistribution({
  records,
  administrator,
}: {
  records: readonly AssessmentRecord[];
  administrator: boolean;
}) {
  const id = useId();
  const [research, setResearch] = useState<ResearchDistribution | null>(null);
  const [researchError, setResearchError] = useState("");
  const [view, setView] = useState<"assessment" | "research">("assessment");
  const [assessmentBand, setAssessmentBand] = useState<RiskBand | null>(null);
  const [researchBand, setResearchBand] = useState<RiskBand | null>(null);
  const assessment = riskDistribution(records);

  useEffect(() => {
    const token = S.apiAccessToken;
    if (!token) {
      setResearch(null);
      setResearchError("Sign in to view saved research predictions.");
      return;
    }
    const controller = new AbortController();
    setResearch(null);
    setResearchError("");
    fetch("/api/research/distribution", {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Saved research predictions could not be loaded.");
        return response.json() as Promise<ResearchDistribution>;
      })
      .then((value) => {
        const counts = new Map<RiskBand, number>();
        for (const row of value.categories) {
          if (!BANDS.includes(row.category) || counts.has(row.category) || !Number.isInteger(row.count) || row.count < 0)
            throw new Error("Saved prediction categories could not be verified.");
          if (!Number.isFinite(row.percentage) || row.percentage < 0 || row.percentage > 100)
            throw new Error("Saved prediction percentages could not be verified.");
          counts.set(row.category, row.count);
        }
        const actual: Record<RiskBand, number> = { "Very Low": 0, Low: 0, Moderate: 0, High: 0, "Very High": 0 };
        for (const row of value.predictions) {
          if (!BANDS.includes(row.risk_band) || !Number.isFinite(row.risk10) || row.risk10 < 0 || row.risk10 > 1 || band(row.risk10) !== row.risk_band)
            throw new Error("A saved prediction failed probability validation.");
          actual[row.risk_band]++;
        }
        if (counts.size !== BANDS.length || value.predictions.length !== value.total ||
            BANDS.some((band) => counts.get(band) !== actual[band]) ||
            BANDS.some((band) => Math.abs((value.categories.find((row) => row.category === band)?.percentage ?? -1) - (value.total ? (actual[band] / value.total) * 100 : 0)) > 0.051) ||
            BANDS.reduce((sum, band) => sum + (counts.get(band) ?? 0), 0) !== value.total ||
            value.research_only !== true || value.clinical_deployment_authorized !== false)
          throw new Error("Saved research totals or research-only provenance could not be verified.");
        if (!controller.signal.aborted) {
          setResearch(value);
          setResearchError("");
          if (records.length === 0 && value.total > 0) setView("research");
        }
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) setResearchError(reason instanceof Error ? reason.message : "Saved research predictions could not be loaded.");
      });
    return () => controller.abort();
  }, [S.apiAccessToken, records.length]);

  const rows = view === "assessment" ? assessment.categories : research?.categories ?? BANDS.map((category) => ({ category, count: 0, percentage: 0 }));
  const selected = view === "assessment" ? assessmentBand : researchBand;
  const setSelected = view === "assessment" ? setAssessmentBand : setResearchBand;
  const filteredAssessments = records.filter((record) => !assessmentBand || band(record.risk) === assessmentBand).slice(0, 5);
  const filteredPredictions = (research?.predictions ?? []).filter((prediction) => !researchBand || prediction.risk_band === researchBand).slice(0, 5);

  return (
    <section className="panel risk-distribution" aria-labelledby={id} data-testid="dashboard-risk-distribution">
      <div className="distribution-heading">
        <h2 id={id}>Cardiovascular Risk Distribution</h2>
        <span>{view === "assessment" ? `${assessment.total} saved assessments` : research ? `${research.total} saved research predictions` : "Loading saved predictions"}</span>
      </div>
      <div className="distribution-tabs" role="group" aria-label="Choose record set">
        <button id={`${id}-assessments-tab`} type="button" aria-pressed={view === "assessment"} aria-controls={`${id}-panel`} onClick={() => setView("assessment")}>Assessment records ({assessment.total})</button>
        <button id={`${id}-research-tab`} type="button" aria-pressed={view === "research"} aria-controls={`${id}-panel`} onClick={() => setView("research")}>Saved research ({research?.total ?? "…"})</button>
      </div>
      <div id={`${id}-panel`} data-testid={view === "research" ? "research-risk-distribution" : undefined} aria-label={view === "assessment" ? "Assessment records distribution" : "Saved research distribution"}>
        {view === "assessment" ? (
          <>
            <p className="distribution-scope">{administrator ? "Persisted illustrative assessment records. Each saved assessment is counted separately." : "Persisted assessment records available to your role. Each saved assessment is counted separately."}</p>
            {assessment.total === 0 && <p role="status">No saved assessments with verifiable risk categories are available.</p>}
            {bandsMarkup(rows, selected, setSelected, "assessment")}
            <p className="distribution-detail" role="status" aria-live="polite">{selected ? `${selected}: ${filteredAssessments.length} shown from ${assessment.categories.find((row) => row.category === selected)?.count ?? 0} saved assessments.` : "Select a category to review matching records."}</p>
            {filteredAssessments.length > 0 && <div className="distribution-record-list" aria-label={selected ? `${selected} assessment records` : "Recent assessment records"}><strong>{selected ? `${selected} records` : "Recent assessment records"}</strong>{filteredAssessments.map((record) => <button type="button" className="link" data-act={`openPatient:${record.pid}`} key={record.id}>{P(record.pid)?.record ?? `Patient record ${record.pid}`} · {(record.risk * 100).toFixed(1)}% · {record.band}</button>)}</div>}
            <p className="distribution-note">Categories are display groupings, not diagnoses. The current assessment estimate is illustrative and is not a WHO-model calculation.</p>
          </>
        ) : (
          <>
            <p className="research-cig-warning distribution-disclosure"><strong>Preliminary Framingham research model for technical demonstration only.</strong> Not validated for the Filipino population or intended for clinical decisions. Saved predictions remain separate from ordinary assessments.</p>
            {researchError && <p role="alert">{researchError}</p>}
            {research && <>
              <p className="distribution-scope">Saved fictional-patient predictions · {research.classification_version} · categories assigned before rounding.</p>
              {bandsMarkup(rows, selected, setSelected, "prediction")}
              <p className="distribution-detail" role="status" aria-live="polite">{selected ? `${selected}: ${filteredPredictions.length} shown from ${research.categories.find((row) => row.category === selected)?.count ?? 0} saved predictions.` : "Select a category to review matching saved predictions."}</p>
              {filteredPredictions.length > 0 && <div className="distribution-record-list" aria-label={selected ? `${selected} saved predictions` : "Recent saved predictions"}><strong>{selected ? `${selected} saved predictions` : "Recent saved predictions"}</strong>{filteredPredictions.map((prediction) => <div key={prediction.prediction_id}><button type="button" className="link" data-act={`openPatient:${prediction.patient_id}`}>{prediction.patient_record_number}</button><span> · {(prediction.risk10 * 100).toFixed(2)}% at 10 years · Prediction #{prediction.prediction_id}</span></div>)}</div>}
              {!research.total && <p role="status">No saved research predictions are available.</p>}
              {!!research.excluded && <p className="distribution-exclusions">{research.excluded} records were excluded because their classification or research provenance could not be verified.</p>}
            </>}
            {!research && !researchError && <p role="status">Loading saved research predictions…</p>}
          </>
        )}
      </div>
    </section>
  );
}
