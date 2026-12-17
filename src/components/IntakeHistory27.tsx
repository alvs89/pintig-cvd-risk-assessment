import {
  FEATURE_NAMES27,
  QUESTIONS27,
  RETIRED_QUESTIONS27,
} from "../services/assessment27";
import { intakes27 } from "../state/intakes27";
import { P, S } from "../state/store";
import { phtDateTime } from "../utils/format";

export function IntakeHistory27({ patientId }: { patientId?: number } = {}) {
  if (!S.user?.active) return null;
  const rows = intakes27.filter(
    (record) =>
      (patientId === undefined || record.patientId === patientId) &&
      (P(record.patientId)?.record ?? "")
        .toLowerCase()
        .includes(patientId === undefined ? S.query.toLowerCase() : ""),
  );
  if (!rows.length) return null;
  return (
    <section className="panel">
      <h2>Saved questionnaire responses</h2>
      <p>
        Saved questionnaire responses are retrieved from the authenticated
        workspace. Questionnaire data is stored separately and does not imply a
        compatible RSF result.
      </p>
      {rows.map((record) => (
        <details key={record.id} className="intake27-section">
          <summary>
            {P(record.patientId)?.record} &middot;{" "}
            {phtDateTime(record.recordedAt)} &middot;{" "}
            {record.demonstration
              ? "Fictional demonstration responses"
              : "No risk calculated"}
          </summary>
          <dl>
            {[...QUESTIONS27, ...RETIRED_QUESTIONS27]
              .filter((question) =>
                Object.hasOwn(record.rawResponses, question.id),
              )
              .map((question) => (
                <div key={question.id} className="intake27-saved">
                  <dt>
                    {question.sharedPrompt && (
                      <span>{question.sharedPrompt} &mdash; </span>
                    )}
                    {question.context && (
                      <span>{question.context} &mdash; </span>
                    )}
                    {question.text}
                    {question.unit && ` (${question.unit})`}
                  </dt>
                  <dd>
                    {record.rawResponses[question.id] || "Not answered"}
                    {!record.applicability[question.id]
                      ? " — Not applicable to the saved response path"
                      : ""}
                  </dd>
                </div>
              ))}
          </dl>
          <p>
            {record.incomplete.length} applicable fields unanswered at save
            time.
          </p>
          <h3>Calculated predictors and provenance</h3>
          <dl className="intake27-derived">
            {FEATURE_NAMES27.map((name) => {
              const value = record.features[name];
              const source = record.featureProvenance[name];
              return (
                <div key={name}>
                  <dt>{name.replaceAll("_", " ")}</dt>
                  <dd>
                    {value == null ? "Unavailable" : String(value)} &middot;{" "}
                    {source.state}; {source.method}
                  </dd>
                </div>
              );
            })}
          </dl>
        </details>
      ))}
    </section>
  );
}
