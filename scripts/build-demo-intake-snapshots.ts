import { createIntake27, fictionalDemoAnswers } from "../src/state/intakes27";
import { screeningSignature } from "../src/services/preAssessment";
import type { Patient, User } from "../src/types/domain";

type Job = {
  patient: Patient;
  workerId: number;
  templateId: number;
  predictors: {
    sbp_mmhg: number;
    dbp_mmhg: number;
    bmi_kg_m2: number;
    current_smoker: number;
    bp_medication: number;
  };
  seedMarker: string;
};

const input = await new Promise<string>((resolve, reject) => {
  let value = "";
  process.stdin.setEncoding("utf8");
  process.stdin.on("data", (chunk) => (value += chunk));
  process.stdin.on("end", () => resolve(value));
  process.stdin.on("error", reject);
});

const jobs = JSON.parse(input) as Job[];
const userFor = (id: number): User => ({
  id,
  name: "PINTIG Synthetic Demonstration Worker",
  email: "worker@pintig.demo",
  pass: "",
  role: "worker",
  active: true,
});

const snapshots = jobs.map((job) => {
  const patient = job.patient;
  const templatePatient = { ...patient, id: job.templateId };
  const answers = fictionalDemoAnswers(templatePatient);
  if (!Object.keys(answers).length)
    throw new Error(`No complete questionnaire template for profile ${job.templateId}.`);

  // Match every questionnaire value that overlaps the seven RSF predictors.
  const { sbp_mmhg: sbp, dbp_mmhg: dbp, bmi_kg_m2: bmi } = job.predictors;
  answers.sbp1 = String(sbp - 1);
  answers.sbp2 = String(sbp + 1);
  answers.dbp1 = String(dbp - 1);
  answers.dbp2 = String(dbp + 1);
  const height = 160 + (job.templateId % 5) * 2;
  answers.illustrativeHeight = String(height);
  answers.illustrativeWeight = ((bmi * height * height) / 10000).toFixed(2);
  answers.hypertension = job.predictors.bp_medication || sbp >= 140 || dbp >= 90 ? "Yes" : "No";
  answers.bpMed = job.predictors.bp_medication ? "1 = yes, now" : "0 = no";
  answers.smokeEver = job.predictors.current_smoker ? "1 = Yes" : "0 = No";
  answers.smokeLastYear = job.predictors.current_smoker ? "1 = Yes" : "0 = No";
  answers.smokeCurrent = job.predictors.current_smoker ? "1 = Yes" : "0 = No";
  if (job.predictors.current_smoker) {
    answers.smokeNow = "10";
    answers.smokeAverage = "10";
    answers.smokeStart = "20";
    answers.smokeStop = "0";
    answers.smokeBreak = "0 = No";
  }

  const screeningAnswers = { warningSigns: "No", cardiovascularHistory: "No" };
  const screening = {
    pid: patient.id,
    answers: screeningAnswers,
    confirmed: screeningSignature(patient, screeningAnswers),
  };
  const snapshot = createIntake27(userFor(job.workerId), patient, screening, answers);
  return {
    ...snapshot,
    demoSeed: job.seedMarker,
    dataStatus: "fictional_demonstration",
    rsfPredictorConsistency: {
      sbp_mmhg: sbp,
      dbp_mmhg: dbp,
      bmi_kg_m2: bmi,
      current_smoker: job.predictors.current_smoker,
      bp_medication: job.predictors.bp_medication,
    },
  };
});

process.stdout.write(JSON.stringify(snapshots));
