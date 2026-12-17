import type { AssessmentRecord, AuditEntry, Patient } from "../types/domain";
import type { Intake27 } from "../state/intakes27";
import type { PreAssessment } from "./preAssessment";
import { screeningSignature } from "./preAssessment";
import { phtDateTime } from "../utils/format";

export class BackendApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(
  path: string,
  token: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new BackendApiError(
      typeof body.detail === "string"
        ? body.detail
        : `PINTIG API request failed (${response.status}).`,
      response.status,
    );
  }
  return response.status === 204
    ? (undefined as T)
    : (response.json() as Promise<T>);
}

type ApiPatient = {
  id: number;
  record_number: string;
  first_name: string;
  middle_name: string;
  last_name: string;
  date_of_birth: string;
  sex: string;
  locality: string;
  facility: string;
  phone: string;
  philhealth_pin: string;
  fictional_demo: boolean;
};

function patientFromApi(item: ApiPatient): Patient {
  return {
    id: item.id,
    record: item.record_number,
    first: item.first_name,
    middle: item.middle_name,
    last: item.last_name,
    dob: item.date_of_birth,
    sex: item.sex,
    locality: item.locality,
    facility: item.facility,
    phone: item.phone,
    pin: item.philhealth_pin,
    fictionalDemo: item.fictional_demo,
  };
}

type ApiAssessment = {
  id: number;
  pid: number;
  uid: number;
  date: string;
  risk: number;
  band: AssessmentRecord["band"];
  model: string;
  inputs: Record<string, string>;
  explanation: string;
  guidance: string;
  guidanceRules: AssessmentRecord["guidanceRules"];
  preAssessmentVersion: string;
  riskBandVersion?: string | null;
};

type ApiScreening = {
  id: number;
  patient_id: number;
  age_years: number;
  protocol_version: string;
  answers: Record<string, string>;
  eligible: boolean;
};

function assessmentFromApi(item: ApiAssessment): AssessmentRecord {
  return {
    ...item,
    date: item.date,
    riskBandVersion: item.riskBandVersion ?? undefined,
    research_only: false,
    clinical_deployment_authorized: false,
  } as AssessmentRecord;
}

export async function loadBackendWorkspace(
  token: string,
  patients: Patient[],
  records: AssessmentRecord[],
  intakes: Intake27[],
  screenings: Map<number, PreAssessment>,
) {
  const [patientRows, assessmentRows, intakeRows, screeningRows] = await Promise.all([
    request<ApiPatient[]>("/api/patients", token),
    request<ApiAssessment[]>("/api/assessments", token),
    request<{ id: number; patient_id: number; screening_id: number; snapshot: Intake27 }[]>("/api/intakes", token),
    request<ApiScreening[]>("/api/screenings", token),
  ]);
  const mappedPatients = patientRows.map(patientFromApi);
  patients.splice(0, patients.length, ...mappedPatients);
  records.splice(0, records.length, ...assessmentRows.map(assessmentFromApi));
  intakes.splice(
    0,
    intakes.length,
    ...intakeRows.map((row) => ({
      ...row.snapshot,
      id: row.id,
      patientId: row.patient_id,
      screeningId: row.screening_id,
      demonstration:
        (row.snapshot as Intake27 & { demoSeed?: string }).demoSeed ===
        "PINTIG-RSF-DEMO-SEED-2026-12-17-v1",
    })),
  );
  screenings.clear();
  for (const row of screeningRows) {
    const patient = mappedPatients.find((item) => item.id === row.patient_id);
    if (!patient) continue;
    screenings.set(row.id, {
      pid: patient.id,
      screeningId: row.id,
      answers: { ...row.answers },
      confirmed: screeningSignature(patient, row.answers),
    });
  }
}

export const apiRequest = request;
export const patientFromApiResponse = patientFromApi;

export async function loadAuditLog(token: string): Promise<AuditEntry[]> {
  const rows = await request<{ user: string; action: string; created_at: string }[]>("/api/audit", token);
  return rows.map((row) => ({
    when: phtDateTime(row.created_at),
    user: row.user,
    action: row.action,
  }));
}
