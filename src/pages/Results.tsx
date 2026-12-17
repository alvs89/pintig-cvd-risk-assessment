import { Fragment } from "react";
import { TenYearProbabilityChart } from "../components/TenYearProbabilityChart";
import { FurtherAssessmentPanel } from "../components/FurtherAssessmentPanel";
import { furtherAssessment } from "../services/furtherAssessment";
import { prototypeFollowUp } from "../services/prototypeFollowUp";
import { styleFromText, withKeys } from "../components/markup";
import { b, guidanceHtml, head, patientIdent, tag } from "../components/shared";
import { generateGuidance } from "../services/guidance";
import { ModelStatus } from "../components/ModelStatus";
import { ResearchCigPanel } from "../components/ResearchCigPanel";
import { PreliminaryResearchCigPanel } from "../components/PreliminaryResearchCigPanel";
import { AssessmentVisualizations } from "../components/AssessmentVisualizations";
import { P, S } from "../state/store";
import { screeningForPatient } from "../services/preAssessment";
import { esc } from "../utils/format";
export function ResultsPage() {
  let r = S.result!,
    p = P(r.pid)!,
    guid = r.guidanceRules || generateGuidance(r.inputs, p);
  const approximateEventsPer100 = Math.round(r.risk * 100);
  const approximateWithoutEventPer100 = 100 - approximateEventsPer100;
  return (
    <>
      {head(
        "Assessment Result",
        p.record + " · 10-year assessment",
        b("← New Assessment", "nav:New Risk Assessment"),
      )}
      <div className={"identity-context"}>{patientIdent(p)}</div>
      <ModelStatus />
      <div className={"twocol"}>
        <div className={"panel"}>
          <div className={"eyebrow"}>
            {"Estimated 10-year major cardiovascular event risk"}
          </div>
          <div className={"risk"}>
            {(r.risk * 100).toFixed(1)}
            {"%"}
          </div>
          {tag(r.band)}
          <div className={"risk-meaning"}>
            <div className={"risk-meaning-title"}>
              <span className={"risk-meaning-icon"} aria-hidden={"true"}>
                {"i"}
              </span>
              {"What does this mean?"}
            </div>
            <p>
              {"Among 100 people with similar recorded risk characteristics, approximately "}
              <strong>{approximateEventsPer100}</strong>
              {" may experience a first major cardiovascular event within 10 years, while approximately "}
              <strong>{approximateWithoutEventPer100}</strong>
              {" may not experience that event within the same period."}
            </p>
            <p className={"risk-meaning-note"}>
              {"This is a model-estimated probability for people with similar recorded characteristics, not a certainty or diagnosis of what will happen to this individual."}
            </p>
          </div>
          <TenYearProbabilityChart risk={r.risk} />
          <div className={"progress"}>
            <div
              style={styleFromText(
                "width:" + Math.min(100, r.risk * 250) + "%",
              )}
            ></div>
          </div>
          <div className={"threshold-box"}>
            <div className={"threshold-title"}>
              {"WHO Five-Tier Category Reference (Display Only)"}
            </div>
            <div className={"threshold-grid"}>
              <div
                className={
                  "threshold-item" + (r.band === "Very Low" ? " active" : "")
                }
              >
                <span className={"label"}>{"Very Low"}</span>
                <span className={"range"}>{"< 5%"}</span>
              </div>
              <div
                className={
                  "threshold-item" + (r.band === "Low" ? " active" : "")
                }
              >
                <span className={"label"}>{"Low"}</span>
                <span className={"range"}>{"5% to < 10%"}</span>
              </div>
              <div
                className={
                  "threshold-item" + (r.band === "Moderate" ? " active" : "")
                }
              >
                <span className={"label"}>{"Moderate"}</span>
                <span className={"range"}>{"10% to < 20%"}</span>
              </div>
              <div
                className={
                  "threshold-item" + (r.band === "High" ? " active" : "")
                }
              >
                <span className={"label"}>{"High"}</span>
                <span className={"range"}>{"20% to < 30%"}</span>
              </div>
              <div
                className={
                  "threshold-item" + (r.band === "Very High" ? " active" : "")
                }
              >
                <span className={"label"}>{"Very High"}</span>
                <span className={"range"}>{"≥ 30%"}</span>
              </div>
            </div>
            <p className="tiny muted">
              WHO 2019 category cutoffs label this illustrative estimate; PINTIG
              does not calculate the WHO risk model.
            </p>
          </div>
          <h3>{"Intended research outcome"}</h3>
          <p className={"tiny"}>
            {
              "The proposed PURE Philippines model targets a first heart attack, stroke, heart failure, or cardiovascular death within 10 years, accounting for non-cardiovascular death. It is not the source of this illustrative estimate."
            }
          </p>
        </div>
        <div className={"panel"}>
          <h2>{"Factors associated with this estimate"}</h2>
          <p className={"muted tiny"}>
            {
              "These factors describe the calculation used for the displayed estimate; they do not establish cause and effect."
            }
          </p>
          <AssessmentVisualizations
            risk={r.risk}
            category={r.band}
            parts={r.parts}
          />
        </div>
      </div>
      <ResearchCigPanel
        patient={p}
        result={r}
        screening={screeningForPatient(S.preAssessment, p)}
        showIllustrativePreview={false}
      />
      <PreliminaryResearchCigPanel
        patient={p}
        result={r}
        screening={screeningForPatient(S.preAssessment, p)}
        accessToken={S.apiAccessToken}
      />
      <FurtherAssessmentPanel
        assessment={r}
        result={furtherAssessment(r.risk, r.band)}
        prototype={prototypeFollowUp(r.risk, r.band, r.inputs)}
      />
      <section className={"panel"}>
        <div className={"section-divider"}>
          <h2>{"General Educational Guidance"}</h2>
          <span className={"tag"}>{"Condition-based guidance"}</span>
        </div>
        <p className={"muted"}>
          {
            "Educational guidance is based on recorded health factors and generated separately from the risk estimate."
          }
        </p>
        {guidanceHtml(guid)}
        <p className={"tiny muted"}>
          {
            "The risk category is not used as a medication or referral threshold."
          }
        </p>
      </section>
      <div className={"panel"}>
        <h2>{"Recorded assessment inputs"}</h2>
        <div className={"threecol"}>
          {withKeys(
            [
              ["Age at assessment", r.ageAtAssessment + " years"],
              ["Sex", p.sex],
              ["Systolic BP", r.inputs.sbp + " mmHg"],
              ["Diastolic BP", r.inputs.dbp + " mmHg"],
              ["BMI", r.inputs.bmi + " kg/m²"],
              ["Current cigarette smoking", r.inputs.currentSmoking],
              [
                "Hypertension medication",
                r.inputs.bpMeds === "Past"
                  ? "Yes, not now"
                  : r.inputs.bpMeds === "Yes"
                    ? "Yes, now"
                    : r.inputs.bpMeds,
              ],
            ].map(([k, v], _index) => (
              <Fragment key={_index}>
                <div className={"snapshot"}>
                  <strong>{esc(k)}</strong>
                  {esc(v)}
                </div>
              </Fragment>
            )),
          )}
        </div>
      </div>
      <div className={"panel"}>
        <h2>{"Assessment details"}</h2>
        <div className={"threecol"}>
          <div className={"snapshot"}>
            <strong>{"Patient"}</strong>
            {p.record}
          </div>
          <div className={"snapshot"}>
            <strong>{"Age at assessment"}</strong>
            {r.ageAtAssessment}
            {" years"}
          </div>
          <div className={"snapshot"}>
            <strong>{"Prediction horizon"}</strong>
            {"10 years"}
          </div>
          <div className={"snapshot"}>
            <strong>{"Assessment information"}</strong>
            {"Framingham-aligned core inputs"}
          </div>
          <div className={"snapshot"}>
            <strong>{"Educational guidance"}</strong>
            {"Based on recorded health factors"}
          </div>
          <div className={"snapshot"}>
            <strong>{"Assessment status"}</strong>
            {esc(r.saved ? "Saved" : "Ready to save")}
          </div>
        </div>
        <div className={"actions"}>
          {r.saved
            ? tag("Saved assessment")
            : b("Save Assessment", "saveAssessment", "primary")}
          {b("Assessment History", "nav:Assessment History")}
          {b("Print", "print")}
        </div>
      </div>
    </>
  );
}
