import { useEffect, useMemo, useState, type PointerEvent as ReactPointerEvent } from "react";
import type { Patient, Result } from "../types/domain";
import type { ScreeningAttestation } from "../services/preAssessmentRules.mjs";
import { validScreeningAttestation } from "../services/preAssessmentRules.mjs";
import { RESEARCH_PREDICTOR_LABELS, researchInputsFor, verifyResearchCif, type VerifiedResearchCif } from "../services/researchCig";
import { band, RISK_BAND_VERSION } from "../utils/risk";
import { ResearchCigPanel } from "./ResearchCigPanel";

type SavedPrediction = { raw: Record<string, unknown>; chart: VerifiedResearchCif; id: number; createdAt: string };
type Props = { patient: Patient; result: Result; screening: ScreeningAttestation | null; accessToken: string | null };
const endpoint = "/api/research/predictions";
const percent = (value: number) => `${(value * 100).toFixed(2)}%`;
const percentagePoints = (value: number) => `${(value * 100).toFixed(2)} pp`;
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

export function PreliminaryResearchCigPanel({ patient, result, screening, accessToken }: Props) {
  const [history, setHistory] = useState<SavedPrediction[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [local, setLocal] = useState<SavedPrediction | null>(null);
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
      setLiveInferenceEnabled(false);
      return;
    }
    setHistory([]);
    setSelectedId(null);
    setLocal(null);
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
    setSelectedId(null);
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
          <div className="eyebrow">Preliminary Framingham research model · fictional demonstration only</div>
          <h2 id="preliminary-cig-heading">Research Cumulative Incidence Function</h2>
          <p className="research-cig-subtitle">Seven observed predictors · competing-risk Random Survival Forest · 10-year horizon</p>
        </div>
        <button className="btn" type="button" onClick={generate} disabled={!eligible || pending}>
          {pending ? "Generating CIF…" : liveInferenceEnabled ? "Run research inference" : "New predictions unavailable"}
        </button>
      </div>
      {!liveInferenceEnabled && <div className="research-cig-warning" role="status">
        <strong>New RSF predictions are temporarily unavailable in this hosted environment.</strong> This preliminary Framingham model is for research demonstration only and is not validated for the Filipino population or intended for clinical decisions. Curves below are previously saved database records tied to their original predictor snapshots; they are not recalculated when this questionnaire changes.
      </div>}
      <ResearchCigPanel patient={patient} result={result} screening={screening} showIllustrativePreview={false} compact />
      {!accessToken && <p role="status">The authenticated local API is not connected. Start the FastAPI service, configure PostgreSQL, and sign in again to enable saved research inference.</p>}
      {accessToken && !screeningValid && <p role="status">Complete the current eligibility and safety screening before requesting a research curve.</p>}
      {accessToken && screeningValid && !predictors && <p role="status">This assessment is not compatible with the seven observed research predictors.</p>}
      {history.length > 0 && <div className="field">
        <label htmlFor="research-cif-history">Saved research predictions for this patient</label>
        <select id="research-cif-history" value={active?.id ?? ""} onChange={(event) => { void selectSaved(Number(event.target.value)); }}>
          {history.map((item) => <option value={item.id} key={item.id}>Prediction #{item.id} · {item.createdAt ? new Date(item.createdAt).toLocaleString() : "saved"}</option>)}
        </select>
      </div>}
      {error && <p className="field-error" role="alert">{error}</p>}
      {pending && <p role="status" aria-live="polite">Running the frozen 500-tree RSF and saving its output…</p>}
      {active && <>
        <div className="research-cig-warning" role="status"><strong>10-year cumulative incidence: {percent(active.chart.risk)} · {String(active.raw.risk_band)}</strong> · Previously saved research prediction #{active.id} from {active.createdAt ? new Date(active.createdAt).toLocaleString() : "the database"}. Model {String(active.raw.modelVersion)}.</div>
        <div className="research-cig-temporal" aria-label="Temporal CIF analysis">
          <h3>Saved cumulative incidence</h3>
          <p>5-year cumulative incidence: <strong>{percent(active.chart.temporal.risk5)}</strong> · 10-year cumulative incidence: <strong>{percent(active.chart.temporal.risk10)}</strong></p>
          <p>Largest annual increase: <strong>{percentagePoints(active.chart.temporal.largestAnnualIncrease.increase)}</strong> ({active.chart.temporal.largestAnnualIncrease.intervals.map((v) => `Years ${v.startYear}–${v.endYear}`).join(", ")}).</p>
          <p>Smallest annual increase: <strong>{percentagePoints(active.chart.temporal.smallestAnnualIncrease.increase)}</strong> ({active.chart.temporal.smallestAnnualIncrease.intervals.map((v) => `Years ${v.startYear}–${v.endYear}`).join(", ")}).</p>
          <label className="research-cig-year-control" htmlFor="saved-cif-year">Inspect the saved CIF by year</label>
          <input id="saved-cif-year" type="range" min="0" max="10" step="0.1" value={inspectedYear} onChange={(event) => { setInspectedYear(Number(event.target.value)); setPlotHover(false); }} aria-describedby="saved-cif-inspection" />
          <output id="saved-cif-inspection" className="research-cig-inspection" aria-live="polite">Year {inspectedYear.toFixed(1)}: <strong>{percent(inspectedProbability)}</strong> cumulative incidence · annual increase for Years {inspectedInterval}–{inspectedInterval + 1}: <strong>{percentagePoints(inspectedIncrease)}</strong></output>
          <details>
            <summary>View annual cumulative incidence and increases</summary>
            <div className="tablewrap"><table><caption>Saved annual cumulative incidence and changes</caption><thead><tr><th scope="col">Interval</th><th scope="col">Cumulative incidence at end</th><th scope="col">Annual increase</th></tr></thead><tbody>
              {active.chart.annual.map((point, index) => { const change = active.chart.temporal.annualIncreases[index]; const isLargest = change.increase === active.chart.temporal.largestAnnualIncrease.increase; const isSmallest = change.increase === active.chart.temporal.smallestAnnualIncrease.increase; return <tr key={point.year} className={isLargest ? "cif-increase-largest" : isSmallest ? "cif-increase-smallest" : undefined}><th scope="row">Years {change.startYear}–{change.endYear}{isLargest ? " · largest increase" : isSmallest ? " · smallest increase" : ""}</th><td>{percent(point.probability)}</td><td>{percentagePoints(change.increase)}</td></tr>; })}
            </tbody></table></div>
          </details>
        </div>
        <details className="research-cig-predictors">
          <summary>Seven predictors used by this model</summary>
          <dl>{Object.entries(RESEARCH_PREDICTOR_LABELS).map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{String((active.raw.predictors as Record<string, unknown>)[key])}</dd></div>)}</dl>
          <p className="tiny muted">BMI is derived from the recorded height and weight. The current-smoking indicator is derived from the smoking-status response. Other collected questionnaire information is stored separately and is not used by this seven-predictor model.</p>
        </details>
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
          <svg className="research-cif-interaction-layer" role="img" viewBox="0 0 640 220" preserveAspectRatio="none" aria-label={`Saved research CIF. Five-year cumulative incidence ${percent(active.chart.temporal.risk5)}; ten-year cumulative incidence ${percent(active.chart.temporal.risk10)}. Use the pointer or year slider to inspect the right-continuous step curve.`} onPointerMove={handlePlotPointer} onPointerLeave={() => { setInspectedYear(10); setPlotHover(false); }}>
            <title>Saved cumulative incidence function from persisted model output</title>
            <rect x="34" y="26" width="572" height="164" fill="transparent" />
          </svg>
          {plotHover && <div className="research-cif-tooltip" role="tooltip"><strong>Year {inspectedYear.toFixed(1)}</strong><span>{percent(inspectedProbability)} cumulative incidence</span><span>Years {inspectedInterval}–{inspectedInterval + 1} increase: {percentagePoints(inspectedIncrease)}</span></div>}
        </div>
        <p className="research-cig-caption">Y-axis: cumulative incidence (%) · X-axis: years since assessment (0–10). Shading marks the largest and smallest annual increases. Values are the saved step-function output; no interpolation is applied.</p>
        <div className="research-cif-legend" aria-label="CIF interval highlights"><span><i className="research-cif-legend-largest" />Largest increase</span><span><i className="research-cif-legend-smallest" />Smallest increase</span><span><i className="research-cif-legend-both" />Both when tied</span></div>
        <p className="research-cig-placeholder-xaxis">Years since assessment · right-continuous CIF step</p>
        <p className="tiny muted">Data source: {String(active.raw.dataset_source)}. Target: first Framingham-recorded CVD event. Competing event: recorded death before CVD, cause unverified. The final recorded step is held to the documented 3,652.5-day administrative horizon; the curve is not interpolated.</p>
      </>}
      {accessToken && !active && !error && !pending && <p className="muted">{liveInferenceEnabled ? "No saved research prediction exists for this patient yet. A new CIF can be generated in the live inference environment." : "No previously saved research prediction exists for this patient. New RSF predictions are unavailable in this hosted demonstration."}</p>}
    </section>
  );
}
