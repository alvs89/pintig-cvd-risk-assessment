/// <reference types="vite/client" />
import {
  useEffect,
  useMemo,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";
import type { Patient, Result } from "../types/domain";
import {
  validScreeningAttestation,
  type ScreeningAttestation,
} from "../services/preAssessmentRules.mjs";
import {
  RESEARCH_CIG27_ENDPOINT,
  research27Compatibility,
  verifyResearchCif27,
  firstThresholdCrossing,
} from "../services/researchCig27";
import type { ResearchCif } from "../services/researchCig";

interface Props {
  patient: Patient;
  result: Result;
  screening: ScreeningAttestation | null;
  showIllustrativePreview?: boolean;
  compact?: boolean;
}
const percent = (x: number) => (x * 100).toFixed(2) + "%";
type CifPoint = { year: number; probability: number };
type HoverPoint = {
  left: number;
  top: number;
  width: number;
  year: number;
  probability: number;
};
const PLACEHOLDER_POINTS: CifPoint[] = [
  { year: 0, probability: 0 },
  { year: 0.5, probability: 0.6 },
  { year: 1, probability: 1.2 },
  { year: 1.8, probability: 1.2 },
  { year: 2.5, probability: 2.1 },
  { year: 3.1, probability: 2.7 },
  { year: 3.7, probability: 3.5 },
  { year: 4.5, probability: 3.5 },
  { year: 5.1, probability: 4.7 },
  { year: 5.7, probability: 5.6 },
  { year: 6, probability: 6.5 },
  { year: 7.2, probability: 6.5 },
  { year: 7.8, probability: 8 },
  { year: 8.4, probability: 9 },
  { year: 8.9, probability: 10.5 },
  { year: 9.3, probability: 12 },
  { year: 9.8, probability: 13.5 },
  { year: 10, probability: 15 },
];

export function stepProbabilityAt(points: readonly CifPoint[], year: number) {
  let probability = 0;
  for (const point of points) {
    if (point.year > year) break;
    probability = point.probability;
  }
  return probability;
}

export function researchCigAxisMaximum(
  risk: number,
  configuredMaximum?: number,
) {
  if (!Number.isFinite(risk) || risk < 0 || risk > 1) {
    throw new RangeError("Cumulative incidence must be between 0 and 1.");
  }
  if (configuredMaximum !== undefined) {
    if (
      !Number.isFinite(configuredMaximum) ||
      configuredMaximum <= 0 ||
      configuredMaximum > 1
    ) {
      throw new RangeError("Configured CIG axis maximum must be in (0, 1].");
    }
    return Math.max(risk, configuredMaximum);
  }
  return Math.min(1, Math.max(0.225, Math.ceil((risk * 1.18) / 0.025) * 0.025));
}

function hoverAtPointer(
  event: ReactPointerEvent<SVGSVGElement>,
  points: readonly CifPoint[],
  viewBoxWidth: number,
  plotLeft: number,
  plotRight: number,
): HoverPoint {
  const bounds = event.currentTarget.getBoundingClientRect();
  const localX = event.clientX - bounds.left;
  const viewX = (localX / bounds.width) * viewBoxWidth;
  const year = Math.max(
    0,
    Math.min(10, ((viewX - plotLeft) / (plotRight - plotLeft)) * 10),
  );
  const localY = event.clientY - bounds.top;
  const padding = 8;
  const gap = 12;
  const rightSpace = Math.max(0, bounds.width - localX - gap - padding);
  const leftSpace = Math.max(0, localX - gap - padding);
  const side = rightSpace >= leftSpace ? "right" : "left";
  const width = Math.max(
    80,
    Math.min(218, side === "right" ? rightSpace : leftSpace),
  );
  return {
    left: side === "right" ? localX + gap : localX - gap - width,
    top: Math.max(4, localY - 68),
    width,
    year,
    probability: stepProbabilityAt(points, year),
  };
}

function ResearchCigHoverTooltip({
  hover,
  illustrative,
}: {
  hover: HoverPoint;
  illustrative: boolean;
}) {
  return (
    <div
      className="research-cig-tooltip"
      data-testid="research-cig-tooltip"
      role="tooltip"
      style={{ left: hover.left, top: hover.top, width: hover.width }}
    >
      <strong>
        {illustrative ? "ILLUSTRATIVE DATA ONLY" : "MODEL-GENERATED DATA"}
      </strong>
      <span>Year since assessment: {hover.year.toFixed(1)}</span>
      <span>
        {illustrative
          ? "Illustrative cumulative incidence:"
          : "Model-derived cumulative incidence of Framingham-recorded CVD:"}
      </span>
      <strong className="research-cig-tooltip-value">
        {illustrative
          ? hover.probability.toFixed(1) + "%"
          : percent(hover.probability)}
      </strong>
      <small>
        {illustrative
          ? "Not a patient-specific prediction or validated research result."
          : "Research proxy; not the intended PURE Philippines endpoint."}
      </small>
    </div>
  );
}
type RemoteState =
  | { kind: "loading" }
  | { kind: "ready"; data: ResearchCif }
  | { kind: "unavailable"; reason: string };

interface VerifiedResearchCigViewProps {
  chart: ResearchCif;
  reference: number;
  year: number;
  axisMaximum?: number;
  onReferenceChange: (value: number) => void;
  onYearChange: (value: number) => void;
}

export function VerifiedResearchCigView({
  chart,
  reference,
  year,
  axisMaximum,
  onReferenceChange,
  onYearChange,
}: VerifiedResearchCigViewProps) {
  const [hover, setHover] = useState<HoverPoint | null>(null);
  const reaching = firstThresholdCrossing(chart, reference);
  const current = chart.annual[year - 1];
  const ceiling = researchCigAxisMaximum(chart.risk, axisMaximum);
  const x = (time: number) => 47 + time * 64;
  const y = (p: number) => 238 - (p / ceiling) * 218;
  const curve = chart.points
    .map((point, index) =>
      index === 0
        ? "M " + x(point.year) + " " + y(point.probability)
        : "H " + x(point.year) + " V " + y(point.probability),
    )
    .join(" ");

  return (
    <>
      <div className="research-cig-toolbar">
        <div className="research-cig-metric">
          <small>Model-derived 10-year recorded-CVD probability</small>
          <strong data-testid="research-cig-risk">{percent(chart.risk)}</strong>
        </div>
        <label>
          Probability reference
          <select
            value={reference}
            onChange={(e) => onReferenceChange(Number(e.target.value))}
          >
            <option value={0.05}>5%</option>
            <option value={0.1}>10%</option>
            <option value={0.2}>20%</option>
            <option value={0.3}>30%</option>
          </select>
        </label>
        <label>
          Inspect year
          <select
            value={year}
            onChange={(e) => onYearChange(Number(e.target.value))}
          >
            {chart.annual.map((p) => (
              <option key={p.year} value={p.year}>
                Year {p.year}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p className="research-cig-reference" role="status" aria-live="polite">
        {reaching
          ? "Selected reference first reached at model day " +
            (reaching.year * 365.25).toFixed(1) +
            " (Year " +
            reaching.year.toFixed(2) +
            ")."
          : "Selected reference not reached by Year 10."}{" "}
        This is a model-curve reference, not the predicted date of a
        cardiovascular event.
      </p>
      <div className="research-cig-graph">
        <div className="research-cig-axis">
          Recorded-CVD cumulative incidence (%)
        </div>
        <div className="research-cig-model-plot">
          <svg
            viewBox="0 0 710 280"
            className="research-cig-svg"
            role="img"
            onPointerMove={(event) =>
              setHover(hoverAtPointer(event, chart.points, 710, 47, 687))
            }
            onPointerLeave={() => setHover(null)}
            aria-label={
              "Research model-generated ten-year step curve ending at " +
              percent(chart.risk) +
              "; inspected Year " +
              year +
              " " +
              percent(current!.probability)
            }
          >
            {[0, 0.25, 0.5, 0.75, 1].map((fraction) => (
              <g key={fraction}>
                <line
                  x1="47"
                  x2="687"
                  y1={y(ceiling * fraction)}
                  y2={y(ceiling * fraction)}
                  className="research-gridline"
                />
                <text
                  x="41"
                  y={y(ceiling * fraction) + 4}
                  textAnchor="end"
                  className="research-axis-text"
                >
                  {percent(ceiling * fraction)}
                </text>
              </g>
            ))}
            {Array.from({ length: 6 }, (_, i) => i * 2).map((yr) => (
              <text
                key={yr}
                x={x(yr)}
                y="266"
                textAnchor="middle"
                className="research-axis-text"
              >
                {yr}
              </text>
            ))}
            <path d={curve} className="research-cif-curve" />
            {[0.05, 0.1, 0.2, 0.3].map((threshold) => (
              <line
                key={threshold}
                aria-label={`${threshold * 100}% probability reference`}
                x1="47"
                x2="687"
                y1={y(threshold)}
                y2={y(threshold)}
                opacity={threshold === reference ? 1 : 0.4}
                className="research-reference-line"
              />
            ))}
            <line
              x1={x(year)}
              x2={x(year)}
              y1={y(current!.probability)}
              y2="238"
              className="research-inspection-line"
            />
            <circle
              cx={x(year)}
              cy={y(current!.probability)}
              r="6"
              className="research-inspection-dot"
            />
            {hover && (
              <g aria-hidden="true" data-testid="research-cig-model-hover-marker">
                <line
                  x1={x(hover.year)}
                  x2={x(hover.year)}
                  y1={y(hover.probability)}
                  y2="238"
                  className="research-inspection-line"
                />
                <circle
                  cx={x(hover.year)}
                  cy={y(hover.probability)}
                  r="6"
                  className="research-inspection-dot"
                />
              </g>
            )}
            <g
              aria-label={`10-year endpoint: ${percent(chart.risk)}`}
              className="research-cig-endpoint"
              data-testid="research-cig-endpoint"
            >
              <circle
                cx={x(10)}
                cy={y(chart.risk)}
                r="4.5"
                className="research-cig-endpoint-dot"
              />
              <text
                x={x(10) - 5}
                y={y(chart.risk) < 40 ? y(chart.risk) + 18 : y(chart.risk) - 12}
                textAnchor="end"
                className="research-cig-endpoint-label"
              >
                10-year endpoint · {percent(chart.risk)}
              </text>
            </g>
          </svg>
          {hover && (
            <ResearchCigHoverTooltip hover={hover} illustrative={false} />
          )}
        </div>
        <div className="research-cig-inspection">
          Year {year}: <strong>{percent(current!.probability)}</strong>{" "}
          cumulative probability
        </div>
        <p className="research-cig-caption">
          Years since assessment (0–10). The curve shows the cumulative
          probability of the Framingham-recorded outcome.
        </p>
      </div>
      <details className="research-cig-details">
        <summary>View original model-derived annual probabilities</summary>
        <div className="tablewrap">
          <table>
            <caption>
              Fictional assessment · Research model cumulative incidence
            </caption>
            <thead>
              <tr>
                <th scope="col">Year</th>
                <th scope="col">CIF</th>
              </tr>
            </thead>
            <tbody>
              {chart.annual.map((point) => (
                <tr key={point.year}>
                  <th scope="row">Year {point.year}</th>
                  <td>{percent(point.probability)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}

function ResearchCigPlaceholder() {
  const [hover, setHover] = useState<HoverPoint | null>(null);
  const x = (year: number) => (year / 10) * 640;
  const y = (probability: number) => 206 - (probability / 20) * 188;
  const curve = PLACEHOLDER_POINTS.map((point, index) =>
    index === 0
      ? `M ${x(point.year)} ${y(point.probability)}`
      : `H ${x(point.year)} V ${y(point.probability)}`,
  ).join(" ");
  const yTicks = [
    { value: 20, position: (18 / 210) * 100 },
    { value: 15, position: (65 / 210) * 100 },
    { value: 10, position: (112 / 210) * 100 },
    { value: 5, position: (159 / 210) * 100 },
    { value: 0, position: (206 / 210) * 100 },
  ];
  return (
    <div
      className="research-cig-placeholder"
      data-testid="research-cig-placeholder"
    >
      <div className="research-cig-placeholder-disclaimer" role="note">
        <strong>Illustrative preview only — not model-generated data.</strong>
        <p>
          This visualization is for interface demonstration only and must not
          be used for clinical decisions.
        </p>
      </div>
      <div className="research-cig-placeholder-heading">
        <h3>Research graph preview</h3>
        <p>Illustrative curve only. No patient-specific prediction is represented.</p>
      </div>
      <div className="research-cig-graph research-cig-placeholder-graph">
        <div className="research-cig-placeholder-chart">
          <div className="research-cig-placeholder-yaxis">
            Cumulative incidence (%)
          </div>
          <div className="research-cig-placeholder-plot">
            <div className="research-cig-placeholder-y-ticks" aria-hidden="true">
              {yTicks.map(({ value, position }) => (
                <span
                  key={value}
                  className="research-cig-y-tick"
                  data-value={value}
                  style={{ top: `${position}%` }}
                >
                  {value}%
                </span>
              ))}
            </div>
            <div className="research-cig-placeholder-canvas">
              <svg
                viewBox="0 0 640 210"
                preserveAspectRatio="none"
                className="research-cig-placeholder-svg"
                role="img"
                onPointerMove={(event) =>
                  setHover(hoverAtPointer(event, PLACEHOLDER_POINTS, 640, 0, 640))
                }
                onPointerLeave={() => setHover(null)}
                aria-label="Illustrative placeholder step curve only. All curve values are fabricated, and no patient prediction or model output is shown."
              >
                {[18, 65, 112, 159, 206].map((lineY) => (
                  <line
                    key={lineY}
                    x1="0"
                    x2="640"
                    y1={lineY}
                    y2={lineY}
                    className="research-gridline"
                  />
                ))}
                <line
                  x1="0"
                  x2="0"
                  y1="18"
                  y2="206"
                  className="research-placeholder-axis-line"
                />
                <line
                  x1="0"
                  x2="640"
                  y1="206"
                  y2="206"
                  className="research-placeholder-axis-line"
                />
                <path
                  d={curve}
                  className="research-cif-curve"
                  data-testid="research-cig-placeholder-curve"
                />
                {hover && (
                  <g
                    aria-hidden="true"
                    data-testid="research-cig-placeholder-hover-marker"
                  >
                    <line
                      x1={x(hover.year)}
                      x2={x(hover.year)}
                      y1={y(hover.probability)}
                      y2="206"
                      className="research-inspection-line"
                    />
                    <circle
                      cx={x(hover.year)}
                      cy={y(hover.probability)}
                      r="6"
                      className="research-cig-placeholder-hover-dot"
                    />
                  </g>
                )}
              </svg>
              {hover && (
                <ResearchCigHoverTooltip hover={hover} illustrative />
              )}
            </div>
            <div className="research-cig-placeholder-x-ticks" aria-hidden="true">
              {[0, 2, 4, 6, 8, 10].map((year) => (
                <span key={year}>{year}</span>
              ))}
            </div>
          </div>
        </div>
        <p className="research-cig-placeholder-xaxis">
          Years since assessment (0–10)
        </p>
      </div>
    </div>
  );
}

function ResearchCigCompatibility({ reasons }: { reasons: string[] }) {
  return (
    <div
      className="research-cig-compatibility"
      data-testid="research-cig-compatibility"
      role="status"
    >
      <p>
        Research model compatibility has not been established for the current
        questionnaire.
      </p>
      <details>
        <summary>
          View compatibility details (SES, diet, smoking and passive exposure)
        </summary>
        <ul>
          {reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      </details>
    </div>
  );
}

export function ResearchCigPanel({ patient, result, screening, showIllustrativePreview = true, compact = false }: Props) {
  const [version, setVersion] = useState(0);
  const [reference, setReference] = useState(0.05);
  const [year, setYear] = useState(10);
  const [response, setResponse] = useState<{
    assessment: Result;
    key: string;
    version: number;
    state: RemoteState;
  } | null>(null);
  const localDevelopment =
    import.meta.env?.DEV === true &&
    typeof window !== "undefined" &&
    (window.location.hostname === "localhost" ||
      window.location.hostname === "127.0.0.1");
  const compatibility = validScreeningAttestation(screening, result.ageAtAssessment)
    ? research27Compatibility(patient, result)
    : { request: null, reasons: ['Complete the eligibility and safety check before requesting a research graph.'] };
  const observed = compatibility.request;
  const signature = JSON.stringify([patient.id, observed, screening]);
  const request = useMemo(() => observed, [signature]);
  const remote: RemoteState = !localDevelopment
    ? {
        kind: "unavailable",
        reason:
          "The hosted deployment does not include the research inference service.",
      }
    : !observed
      ? { kind: "unavailable", reason: compatibility.reasons.join(" ") }
      : response?.assessment === result &&
          response.key === signature &&
          response.version === version
        ? response.state
        : { kind: "loading" };
  const showPlaceholder = remote.kind !== "ready";

  useEffect(() => {
    if (compact || !localDevelopment || !request) return;
    const controller = new AbortController();
    const update = (state: RemoteState) =>
      setResponse({
        assessment: result,
        key: signature,
        version,
        state,
      });
    const unavailable: RemoteState = {
      kind: "unavailable",
      reason:
        "The cumulative probability graph could not be generated. Please try again or contact the system administrator.",
    };
    const timeout = setTimeout(() => {
      update(unavailable);
      controller.abort();
    }, 50000);
    update({ kind: "loading" });
    fetch(RESEARCH_CIG27_ENDPOINT, {
      method: "POST",
      mode: "cors",
      cache: "no-store",
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        "X-Pintig-Research": "questionnaire-27-cig-research-only",
      },
      body: JSON.stringify(request),
    })
      .then(async (response) => {
        if (!response.ok) throw Error("Local research model unavailable");
        return response.json();
      })
      .then((json: unknown) => {
        if (controller.signal.aborted) return;
        const verified = verifyResearchCif27(json);
        if (!verified) throw Error("Research model response failed CIF checks");
        update({ kind: "ready", data: verified });
      })
      .catch(() => {
        if (!controller.signal.aborted) update(unavailable);
      })
      .finally(() => clearTimeout(timeout));
    return () => {
      controller.abort();
      clearTimeout(timeout);
    };
  }, [localDevelopment, request, version, result, signature]);

  const chart = remote.kind === "ready" ? remote.data : null;

  if (compact) {
    return (
      <div className="research-cig-compatibility" data-testid="research-cig-compatibility" role="status">
        <strong>Questionnaire compatibility</strong>
        {observed ? (
          <p>The current questionnaire meets the recorded research-input checks. This does not enable new hosted predictions.</p>
        ) : (
          <>
            <p>Compatibility with the 27-predictor research workflow has not been established for this questionnaire.</p>
            <details>
              <summary>View compatibility details</summary>
              <ul>{compatibility.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
            </details>
          </>
        )}
      </div>
    );
  }

  return (
    <section
      className="panel research-cig"
      aria-labelledby="research-cig-heading"
    >
      <div className="research-cig-heading">
        <div>
          <div className="eyebrow">Research use only · fictional patients</div>
          <h2 id="research-cig-heading">
            Research Cumulative Incidence Graph (CIG)
          </h2>
          <p className="research-cig-subtitle">
            {localDevelopment
              ? "Framingham-based research visualization · Intended PURE Philippines outcome differs"
              : "Hosted illustrative preview · Research-model inference service not deployed"}
          </p>
        </div>
        <button
          className="btn"
          type="button"
          onClick={() => setVersion((v) => v + 1)}
          disabled={!localDevelopment || !observed || remote.kind === "loading"}
        >
          Refresh research CIG
        </button>
      </div>
      {!showPlaceholder && (
        <div className="research-cig-warning" role="note">
          <strong>Research use only — not clinically validated.</strong>
          This Framingham model does not replace the illustrative assessment
          estimate. Do not use this graph to make care, medication, or referral
          decisions.
        </div>
      )}
      {remote.kind === "loading" && (
        <p role="status" aria-live="polite">
          Generating research graph…
        </p>
      )}
      {showPlaceholder && showIllustrativePreview && <ResearchCigPlaceholder />}
      {showPlaceholder && !observed && (
        <ResearchCigCompatibility reasons={compatibility.reasons} />
      )}
      {remote.kind === "unavailable" && observed && (
        <div className="research-cig-empty" role="status">
          <strong>Research graph unavailable</strong>
          <p>{remote.reason}</p>
        </div>
      )}
      {chart && (
        <VerifiedResearchCigView
          chart={chart}
          reference={reference}
          year={year}
          onReferenceChange={setReference}
          onYearChange={setYear}
        />
      )}
    </section>
  );
}
