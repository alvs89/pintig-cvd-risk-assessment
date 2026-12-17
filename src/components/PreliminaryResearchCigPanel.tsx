import { useEffect, useMemo, useState, type PointerEvent as ReactPointerEvent } from "react";
import type { Patient, Result } from "../types/domain";
import type { ScreeningAttestation } from "../services/preAssessmentRules.mjs";
import { validScreeningAttestation } from "../services/preAssessmentRules.mjs";
import { RESEARCH_PREDICTOR_LABELS, researchInputsFor, verifyResearchCif, type VerifiedResearchCif } from "../services/researchCig";
import { band, RISK_BAND_VERSION } from "../utils/risk";
import { ResearchCigPanel } from "./ResearchCigPanel";
import { phtDateTime } from "../utils/format";

type SavedPrediction = { raw: Record<string, unknown>; chart: VerifiedResearchCif; id: number; createdAt: string };
type Props = { patient: Patient; result: Result; screening: ScreeningAttestation | null; accessToken: string | null };
const endpoint = "/api/research/predictions";
const percent = (value: number) => `${(value * 100).toFixed(2)}%`;
const percentagePoints = (value: number) => `${(value * 100).toFixed(2)} pp`;
const predictorDisplayLabels: Record<string, string> = {
  age_years: "Age",
  sex_male: "Sex",
  sbp_mmhg: "Systolic blood pressure",
  dbp_mmhg: "Diastolic blood pressure",
  bmi_kg_m2: "BMI",
  current_smoker: "Current smoker",
  bp_medication: "Blood pressure medication",
};
const xFor = (year: number) => 34 + (year / 10) * 572;
const yFor = (value: number, max: number) => 190 - Math.max(0, Math.min(1, value / max)) * 164;

function probabilityAt(points: VerifiedResearchCif["points"], year: number) {
  let probability = 0;
  for (const point of points) {
    if (point.year > year) break;
    probability = point.probability;
  }
  return probability;
}

function savedForPatient(raw: Record<string, unknown>, patientId: number) {
  const chart = verifyResearchCif(raw);
  const snapshot = raw.predictors;
  if (!chart || raw.patient_id !== patientId || typeof raw.prediction_id !== "number" ||
      raw.risk_band_version !== RISK_BAND_VERSION || raw.risk_band !== band(chart.risk) ||
      raw.research_only !== true || raw.clinical_deployment_authorized !== false ||
      typeof snapshot !== "object" || snapshot === null || Array.isArray(snapshot) ||
      Object.keys(snapshot).length !== 7 || Object.keys(RESEARCH_PREDICTOR_LABELS).some((key) =>
        typeof (snapshot as Record<string, unknown>)[key] !== "number" || !Number.isFinite((snapshot as Record<string, number>)[key]))) return null;
  return { raw, chart, id: raw.prediction_id, createdAt: String(raw.created_at ?? "") };
}

function pathFor(points: VerifiedResearchCif["points"], max: number) {
  const yFor = (value: number) => 190 - Math.max(0, Math.min(1, value / max)) * 164;
  let path = `M ${xFor(points[0].year)} ${yFor(points[0].probability)}`;
  for (let i = 1; i < points.length; i++) {
    path += ` H ${xFor(points[i].year)} V ${yFor(points[i].probability)}`;
  }
  return path;
}

function predictorValue(key: string, predictors: Record<string, unknown>) {
  const value = predictors[key];
  if (key === "sex_male") return value === 1 ? "Male" : "Female";
  if (key === "current_smoker") return value === 1 ? "Yes" : "No";
  if (key === "bp_medication") return value === 1 ? "Yes" : "No";
  const unit: Record<string, string> = {
    age_years: " years",
    sbp_mmhg: " mmHg",
    dbp_mmhg: " mmHg",
    bmi_kg_m2: " kg/m²",
  };
  return `${String(value)}${unit[key] ?? ""}`;
}

export function PreliminaryResearchCigPanel({ patient, result, screening, accessToken }: Props) {
  const [history, setHistory] = useState<SavedPrediction[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [local, setLocal] = useState<SavedPrediction | null>(null);
  const [newlyGeneratedId, setNewlyGeneratedId] = useState<number | null>(null);
  const [liveInferenceEnabled, setLiveInferenceEnabled] = useState(false);
  const [inspectedYear, setInspectedYear] = useState(10);
  const [plotHover, setPlotHover] = useState(false);
  const predictors = useMemo(() => researchInputsFor(patient, result), [patient, result]);
  const screeningValid = validScreeningAttestation(screening, result.ageAtAssessment);
  const eligible = liveInferenceEnabled && !!accessToken && !!predictors && screeningValid;
  const active = local ?? history.find((item) => item.id === selectedId) ?? history[0] ?? null;
  const axisMax = active ? Math.min(1, Math.max(0.05, Math.ceil((active.chart.risk / 0.05) * 1.15) * 0.05)) : 0.1;
  const inspectedProbability = active ? probabilityAt(active.chart.points, inspectedYear) : 0;
  const inspectedInterval = Math.min(9, Math.max(0, Math.floor(inspectedYear)));
  const inspectedIncrease = active?.chart.temporal.annualIncreases[inspectedInterval]?.increase ?? 0;
  const handlePlotPointer = (event: ReactPointerEvent<SVGSVGElement>) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    if (!bounds.width) return;
    const viewX = ((event.clientX - bounds.left) / bounds.width) * 640;
    setInspectedYear(Math.max(0, Math.min(10, ((viewX - 34) / 572) * 10)));
    setPlotHover(true);
  };

  useEffect(() => {
    if (!accessToken || !patient.id) {
      setHistory([]);
      setSelectedId(null);
      setLocal(null);
      setNewlyGeneratedId(null);
      setLiveInferenceEnabled(false);
      return;
    }
    setHistory([]);
    setSelectedId(null);
    setLocal(null);
    setNewlyGeneratedId(null);
    setError("");
    const controller = new AbortController();
    fetch("/health", { cache: "no-store", signal: controller.signal }).then(async (response) => {
      if (!response.ok) throw new Error("Service status is unavailable.");
      return response.json();
    }).then((health: { live_inference_enabled?: unknown }) => {
      if (!controller.signal.aborted) setLiveInferenceEnabled(health.live_inference_enabled === true);
    }).catch(() => {
      if (!controller.signal.aborted) setLiveInferenceEnabled(false);
    });
    fetch(`${endpoint}?patient_id=${patient.id}`, {
      headers: { Authorization: `Bearer ${accessToken}` },
      cache: "no-store",
      signal: controller.signal,
    }).then(async (response) => {
      if (!response.ok) throw new Error("Saved research history is unavailable.");
      return response.json();
    }).then((rows: Record<string, unknown>[]) => {
      if (controller.signal.aborted) return;
      const invalidPatientRow = rows.some((raw) => raw.patient_id !== patient.id);
      const saved = rows.flatMap((raw) => {
        const item = savedForPatient(raw, patient.id);
        return item ? [item] : [];
      });
      setHistory(saved);
      setSelectedId(saved[0]?.id ?? null);
      setError(invalidPatientRow ? "Saved research history returned a different patient identity; mismatched records were hidden." : "");
    }).catch((reason: unknown) => {
      if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Saved research history is unavailable.");
    });
    return () => controller.abort();
  }, [accessToken, patient.id]);

  const generate = async () => {
    if (!eligible || !predictors || !screening || !accessToken) return;
    setPending(true);
    setError("");
    setLocal(null);
    setNewlyGeneratedId(null);
    setInspectedYear(10);
    try {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${accessToken}` },
        cache: "no-store",
        body: JSON.stringify({ patient_id: patient.id, predictors, screening }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(typeof body.detail === "string" ? body.detail : "Research inference or database persistence failed.");
      }
      const raw: Record<string, unknown> = await response.json();
      const chart = verifyResearchCif(raw);
      if (!chart || typeof raw.prediction_id !== "number" || raw.patient_id !== patient.id ||
          raw.risk_band_version !== RISK_BAND_VERSION || raw.risk_band !== band(chart.risk) ||
          raw.research_only !== true || raw.clinical_deployment_authorized !== false ||
          typeof raw.predictors !== "object" || raw.predictors === null ||
          Object.entries(predictors).some(([key, value]) => (raw.predictors as Record<string, unknown>)[key] !== value))
        throw new Error("The saved response did not match this patient, predictor snapshot, classification, or research-only provenance; no graph was displayed.");
      const saved = { raw, chart, id: raw.prediction_id, createdAt: String(raw.created_at ?? "") };
      setLocal(saved);
      setNewlyGeneratedId(saved.id);
      setHistory((existing) => [saved, ...existing.filter((item) => item.id !== saved.id)]);
      setSelectedId(saved.id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Research inference is unavailable.");
    } finally {
      setPending(false);
    }
  };

  const selectSaved = async (predictionId: number) => {
    setLocal(null);
    setSelectedId(predictionId);
    setNewlyGeneratedId(null);
    setInspectedYear(10);
    setPlotHover(false);
    if (!accessToken) return;
    setPending(true);
    setError("");
    try {
      const response = await fetch(`${endpoint}/${predictionId}?patient_id=${patient.id}`, {
        headers: { Authorization: `Bearer ${accessToken}` }, cache: "no-store",
      });
      if (!response.ok) throw new Error("That saved prediction could not be retrieved for this patient.");
      const raw: Record<string, unknown> = await response.json();
      const saved = savedForPatient(raw, patient.id);
      if (!saved || saved.id !== predictionId) throw new Error("The saved prediction identity or provenance did not match; no graph was displayed.");
      setLocal(saved);
      setSelectedId(predictionId);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The saved prediction could not be retrieved.");
      setSelectedId(null);
    } finally {
      setPending(false);
    }
  };

  return (
    <section className="panel research-cig" aria-labelledby="preliminary-cig-heading" data-testid="preliminary-rsf-panel">
      <div className="research-cig-heading">
        <div>
          <div className="eyebrow">Research only · fictional patient</div>
          <h2 id="preliminary-cig-heading">Cumulative incidence function</h2>
          <p className="research-cig-subtitle">10-year cardiovascular risk estimate</p>
        </div>
        {liveInferenceEnabled && <button className="btn primary" type="button" onClick={generate} disabled={!eligible || pending}>
          {pending ? "Generating estimate…" : "Generate new research estimate"}
        </button>}
      </div>
      <div className="research-cig-warning research-cig-primary-notice" role="note">
        <strong>Research-only estimate for a fictional patient.</strong> This preliminary Framingham model is not validated for the Filipino population or for clinical decisions.{!liveInferenceEnabled && " New predictions are unavailable in this hosted environment."} Saved results remain linked to their original predictor snapshots.
      </div>
      <details className="research-cig-secondary research-cig-compatibility-section">
        <summary>Questionnaire compatibility</summary>
        <ResearchCigPanel patient={patient} result={result} screening={screening} showIllustrativePreview={false} compact />
      </details>
      {!accessToken && <p role="status">Sign in to retrieve saved research results.</p>}
      {history.length > 0 && <div className="research-cig-history-control">
        <label htmlFor="research-cif-history">Saved result</label>
        <select id="research-cif-history" value={active?.id ?? ""} onChange={(event) => { void selectSaved(Number(event.target.value)); }}>
          {history.map((item) => <option value={item.id} key={item.id}>#{item.id} · {item.createdAt ? phtDateTime(item.createdAt) : "Previously saved"}</option>)}
        </select>
      </div>}
      {error && <p className="field-error" role="alert">{error}</p>}
      {pending && <p role="status" aria-live="polite">Updating the research result…</p>}
      {active && <>
        <div className="research-cig-metrics" aria-label="Saved cardiovascular risk summary">
          <article className="research-cig-risk-primary"><span>10-year cumulative incidence</span><strong data-testid="research-cif-risk-10-year">{percent(active.chart.temporal.risk10)}</strong><span>{newlyGeneratedId === active.id ? "Generated now · saved result" : "Previously saved result"} #{active.id}</span></article>
          <article className="research-cig-metric"><span>Risk classification</span><strong className={`risk-category risk-category-${String(active.raw.risk_band).toLowerCase().replaceAll(" ", "-")}`}>{String(active.raw.risk_band)}</strong><small>Research display category</small></article>
          <article className="research-cig-metric"><span>5-year cumulative incidence</span><strong data-testid="research-cif-risk-5-year">{percent(active.chart.temporal.risk5)}</strong></article>
          <article className="research-cig-metric"><span>Largest annual increase</span><strong>{percentagePoints(active.chart.temporal.largestAnnualIncrease.increase)}</strong><small>{active.chart.temporal.largestAnnualIncrease.intervals.map((v) => `Years ${v.startYear}–${v.endYear}`).join(", ")}</small></article>
          <article className="research-cig-metric"><span>Smallest annual increase</span><strong>{percentagePoints(active.chart.temporal.smallestAnnualIncrease.increase)}</strong><small>{active.chart.temporal.smallestAnnualIncrease.intervals.map((v) => `Years ${v.startYear}–${v.endYear}`).join(", ")}</small></article>
        </div>
        <div className="research-cig-model-meta">Saved {active.createdAt ? phtDateTime(active.createdAt) : "date unavailable"} <span aria-hidden="true">·</span> Model {String(active.raw.modelVersion)}</div>
        <section className="research-cig-chart-section" aria-labelledby="saved-cif-chart-title">
          <h3 id="saved-cif-chart-title">Cumulative incidence over 10 years</h3>
          <div className="research-cig-axis-layout">
            <div className="research-cig-y-axis-title">Cumulative incidence (%)</div>
            <div className="research-cig-plot saved-cif-plot" role="group" aria-label="Saved cumulative incidence function chart">
          <svg viewBox="0 0 640 220" preserveAspectRatio="none" aria-hidden="true">
            {[0, 0.25, 0.5, 0.75, 1].map((fraction) => {
              const value = fraction * axisMax;
              const y = yFor(value, axisMax);
              return <g key={fraction}><line x1="34" x2="606" y1={y} y2={y} className="research-gridline" /><text x="28" y={y - 4} textAnchor="end" className="research-cig-axis-label">{(value * 100).toFixed(value * 100 < 10 ? 1 : 0)}%</text></g>;
            })}
            {[0, 2, 4, 6, 8, 10].map((year) => <text key={year} x={xFor(year)} y="211" textAnchor="middle" className="research-cig-axis-label">{year}</text>)}
            {active.chart.temporal.annualIncreases.map((interval) => {
              const largest = interval.increase === active.chart.temporal.largestAnnualIncrease.increase;
              const smallest = interval.increase === active.chart.temporal.smallestAnnualIncrease.increase;
              const highlight = largest && smallest ? "both" : largest ? "largest" : smallest ? "smallest" : null;
              return highlight ? <rect key={interval.startYear} x={xFor(interval.startYear)} y="26" width={xFor(interval.endYear) - xFor(interval.startYear)} height="164" className={`research-cif-interval-${highlight}`} /> : null;
            })}
            <path d={pathFor(active.chart.points, axisMax)} className="research-cif-curve" data-testid="preliminary-rsf-cif-curve" />
            {[5, 10].map((year) => { const probability = active.chart.annual[year - 1].probability; return <g key={year} className={`research-cif-horizon research-cif-horizon-${year}`}><line x1={xFor(year)} x2={xFor(year)} y1="26" y2="190" /><circle cx={xFor(year)} cy={yFor(probability, axisMax)} r="5" /><text x={xFor(year) - (year === 10 ? 5 : 0)} y={Math.max(17, yFor(probability, axisMax) - 10)} textAnchor={year === 10 ? "end" : "middle"}>{year}-year · {percent(probability)}</text></g>; })}
            <line x1={xFor(inspectedYear)} x2={xFor(inspectedYear)} y1="26" y2="190" className="research-cif-inspection-line" />
            <circle cx={xFor(inspectedYear)} cy={yFor(inspectedProbability, axisMax)} r="5" className="research-cif-inspection-point" />
          </svg>
          <svg className="research-cif-interaction-layer" role="img" viewBox="0 0 640 220" preserveAspectRatio="none" aria-label={`Saved research CIF. Five-year cumulative incidence ${percent(active.chart.temporal.risk5)}; ten-year cumulative incidence ${percent(active.chart.temporal.risk10)}. Use the pointer or year slider to inspect the right-continuous step curve.`} onPointerMove={handlePlotPointer} onPointerLeave={() => { setPlotHover(false); }}>
            <title>Saved cumulative incidence function from persisted model output</title>
            <rect x="34" y="26" width="572" height="164" fill="transparent" />
          </svg>
            {plotHover && <div className="research-cig-tooltip saved-cif-tooltip" role="tooltip"><strong>Year {inspectedYear.toFixed(1)}</strong><span>{percent(inspectedProbability)} cumulative incidence</span><span>Annual increase for Years {inspectedInterval}–{inspectedInterval + 1}: {percentagePoints(inspectedIncrease)}</span></div>}
            </div>
          </div>
          <p className="research-cig-x-axis-title">Years Since Assessment</p>
          <div className="research-cig-year-inspector">
            <label className="research-cig-year-control" htmlFor="saved-cif-year">Inspect a year</label>
            <input id="saved-cif-year" type="range" min="0" max="10" step="0.1" value={inspectedYear} aria-label="Select a year on the cumulative incidence curve" aria-valuetext={`Year ${inspectedYear.toFixed(1)}, ${percent(inspectedProbability)} cumulative incidence, annual increase for Years ${inspectedInterval} to ${inspectedInterval + 1}: ${percentagePoints(inspectedIncrease)}`} onChange={(event) => { setInspectedYear(Number(event.target.value)); setPlotHover(false); }} aria-describedby="saved-cif-inspection" />
            <output id="saved-cif-inspection" className="research-cig-inspection" aria-live="polite">Year {inspectedYear.toFixed(1)} · <strong>{percent(inspectedProbability)}</strong> cumulative incidence · annual increase for Years {inspectedInterval}–{inspectedInterval + 1}: <strong>{percentagePoints(inspectedIncrease)}</strong></output>
          </div>
          <div className="research-cif-legend" aria-label="Chart interval key"><span><i className="research-cif-legend-largest" />Largest annual increase</span><span><i className="research-cif-legend-smallest" />Smallest annual increase</span><span><i className="research-cif-legend-both" />Largest and smallest are tied</span></div>
        </section>
        <details className="research-cig-secondary">
          <summary>Annual cumulative incidence</summary>
          <div className="tablewrap"><table><caption>Saved annual cumulative incidence and changes</caption><thead><tr><th scope="col">Year</th><th scope="col">Cumulative incidence</th><th scope="col">Annual increase</th></tr></thead><tbody>
            {active.chart.annual.map((point, index) => { const change = active.chart.temporal.annualIncreases[index]; const isLargest = change.increase === active.chart.temporal.largestAnnualIncrease.increase; const isSmallest = change.increase === active.chart.temporal.smallestAnnualIncrease.increase; return <tr key={point.year} className={isLargest ? "cif-increase-largest" : isSmallest ? "cif-increase-smallest" : undefined}><th scope="row">Year {point.year}{isLargest ? " · largest increase" : isSmallest ? " · smallest increase" : ""}</th><td>{percent(point.probability)}</td><td>{percentagePoints(change.increase)}</td></tr>; })}
          </tbody></table></div>
        </details>
        <details className="research-cig-secondary research-cig-predictors">
          <summary>Model input predictors</summary>
          <dl data-testid="research-cif-predictor-grid">{Object.entries(RESEARCH_PREDICTOR_LABELS).map(([key]) => <div key={key}><dt>{predictorDisplayLabels[key]}</dt><dd>{predictorValue(key, active.raw.predictors as Record<string, unknown>)}</dd></div>)}</dl>
          <p className="tiny muted">BMI is derived from recorded height and weight. Current smoking is derived from the smoking-status response.</p>
        </details>
        <details className="research-cig-secondary">
          <summary>Model information and methodology</summary>
          <dl className="research-cig-provenance"><div><dt>Model version</dt><dd>{String(active.raw.modelVersion)}</dd></div><div><dt>Dataset</dt><dd>{String(active.raw.dataset_source)}</dd></div><div><dt>Outcome</dt><dd>First recorded cardiovascular event</dd></div><div><dt>Competing event</dt><dd>Recorded death before cardiovascular event; cause unverified</dd></div><div><dt>Classification</dt><dd>WHO 2019 CVD category display bands; probability classified before rounding. This is not a WHO model output.</dd></div><div><dt>Source record</dt><dd>Saved research prediction #{active.id} · {active.createdAt ? phtDateTime(active.createdAt) : "timestamp unavailable"}</dd></div></dl>
          <p className="tiny muted">The stored step-function values are shown without smoothing or interpolation. This preliminary Framingham model is not validated for the Filipino population and is not a clinical decision tool.</p>
        </details>
      </>}
      {accessToken && !active && !error && !pending && <p className="muted">{liveInferenceEnabled ? "No saved research prediction exists for this patient yet. A new CIF can be generated in the live inference environment." : "No previously saved research prediction exists for this patient. New RSF predictions are unavailable in this hosted demonstration."}</p>}
    </section>
  );
}
