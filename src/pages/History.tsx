import { Fragment } from "react";
import { IntakeHistory27 } from "../components/IntakeHistory27";
import { ResearchPredictionHistory } from "../components/ResearchPredictionHistory";
import { TenYearProbabilityChart } from "../components/TenYearProbabilityChart";
import { FurtherAssessmentPanel } from "../components/FurtherAssessmentPanel";
import { storedFurtherAssessment } from "../services/furtherAssessment";
import { storedPrototypeFollowUp } from "../services/prototypeFollowUp";
import { ModelStatus } from "../components/ModelStatus";
import { CumulativeIncidencePanel } from "../components/CumulativeIncidencePanel";
import {
  SavedAssessmentProvenance,
  SavedQuestionnaireSections,
} from "../components/SavedAssessmentHistory";
import {
  htmlAttributes,
  Select,
  styleFromText,
  withKeys,
} from "../components/markup";
import {
  b,
  guidanceHtml,
  head,
  patientIdent,
  recordsTable,
  storedGuidance,
  tag,
} from "../components/shared";
import { P, records, S, U } from "../state/store";
import { dt, esc } from "../utils/format";
export function HistoryPage() {
  const list = records.filter((r) => {
    let p = P(r.pid)!;
    return (
      (p.record + " AST-" + r.id)
        .toLowerCase()
        .includes(S.query.trim().toLowerCase()) &&
      (S.filter === "All" || r.band === S.filter)
    );
  });
  return (
    <>
      {head(
        "Assessment History",
        "Review preserved previous assessment records.",
      )}
      <IntakeHistory27 />
      <ResearchPredictionHistory />
      <section className={"panel"}>
        <div
          className={"toolbar pintig-table-filters"}
          role={"search"}
          aria-label={"Filter assessment history"}
        >
          <input
            className={"search"}
            type={"search"}
            id={"historySearch"}
            placeholder={"Patient record or assessment ID"}
            aria-label={"Search assessment history"}
            value={S.query}
            onChange={() => {}}
          />
          <Select
            id={"historyCategory"}
            className={"search"}
            style={styleFromText("max-width:180px")}
            aria-label={"Risk category"}
          >
            {withKeys(
              ["All", "Very Low", "Low", "Moderate", "High", "Very High"].map(
                (a, _index) => (
                  <Fragment key={_index}>
                    <option
                      {...htmlAttributes(S.filter === a ? "selected" : "")}
                    >
                      {a}
                    </option>
                  </Fragment>
                ),
              ),
            )}
          </Select>
          {b("Clear", "clearHistory")}
        </div>
        <div id={"historyLiveResults"} className={"pintig-live-results"}>
          <div className={"pintig-count"}>
            {list.length}
            {" of "}
            {records.length}
            {" assessments"}
          </div>
          {recordsTable(list)}
        </div>
      </section>
    </>
  );
}

export function RecordPage() {
  let r = records.find((x) => x.id === S.historyId);
  if (!r) return <HistoryPage />;
  let p = P(r.pid)!;
  return (
    <>
      {head(
        "Assessment AST-" + String(r.id).padStart(4, "0"),
        p.record + " · Saved assessment",
        b("← History", "nav:Assessment History"),
      )}
      <div className={"identity-context"}>{patientIdent(p)}</div>
      <ModelStatus modelVersion={r.model} />
      <dl className="history-assessment-meta" aria-label="Assessment metadata">
        <div>
          <dt>Assessment date</dt>
          <dd>{dt(r.date)}</dd>
        </div>
        <div>
          <dt>Assessor</dt>
          <dd>{U(r.uid)?.name || "Unknown"}</dd>
        </div>
      </dl>
      <div className={"panel"}>
        <div className={"eyebrow"}>{"Ten-year estimate"}</div>
        <div className={"risk"}>
          {(r.risk * 100).toFixed(1)}
          {"%"}
        </div>
        {tag(r.band)}
        <TenYearProbabilityChart risk={r.risk} />
      </div>
      <SavedAssessmentProvenance record={r} />
      <CumulativeIncidencePanel
        compatibleOnly
        key={r.id}
        risk={r.risk}
        patientId={r.pid}
        cif={r.cif}
        predictionContext={r.predictionContext}
        storedModelVersion={r.model}
      />
      <FurtherAssessmentPanel
        assessment={r}
        result={storedFurtherAssessment(
          r.furtherAssessmentGuidance,
          r.risk,
          r.band,
          r.model,
        )}
        prototype={
          r.prototypeFollowUpGuidance
            ? storedPrototypeFollowUp(
                r.prototypeFollowUpGuidance,
                r.risk,
                r.band,
                r.model,
              )
            : undefined
        }
      />
      <div className={"panel"}>
        <h2>{"Recorded assessment information"}</h2>
        <SavedQuestionnaireSections record={r} patientRecord={p.record} />
        <h3>{"Assessment explanation"}</h3>
        <p>{esc(r.explanation)}</p>
        <h3>{"General Educational Guidance"}</h3>
        {storedGuidance(r).length ? (
          guidanceHtml(storedGuidance(r))
        ) : (
          <>
            <p>{esc(r.guidance)}</p>
          </>
        )}
        <div className={"actions"}>
          {b("Print record", "print")}
          {b("Back", "nav:Assessment History")}
        </div>
      </div>
    </>
  );
}
