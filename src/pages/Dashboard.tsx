import { b, head, metric, recordsTable } from "../components/shared";
import { patients, records, S, savedScreenings } from "../state/store";
import { intakes27 } from "../state/intakes27";
import { RiskDistributionChart } from "../components/RiskDistributionChart";
import { ResearchRiskDistribution } from "../components/ResearchRiskDistribution";
export function DashboardPage() {
  const admin = S.user!.role === "admin";
  return (
    <>
      {head(
        admin ? "Administrator Dashboard" : "Healthcare Dashboard",
        "Patient and assessment activity overview.",
      )}
      <div className="cards" aria-label="Database-backed workspace statistics">
        {metric("Registered patients", patients.length)}
        {metric("Eligibility screenings", savedScreenings.size)}
        {metric("Saved questionnaires", intakes27.length)}
        {metric("Ordinary assessments", records.length)}
      </div>
      <div className={"twocol"}>
        <div className={"panel"}>
          <h2>{"Quick actions"}</h2>
          <div className={"actions"}>
            {b("Patient Management", "nav:Patient Management")}
            {b("New Assessment", "nav:New Risk Assessment")}
            {b(
              admin ? "User Accounts" : "Assessment History",
              "nav:" + (admin ? "User Accounts" : "Assessment History"),
            )}
          </div>
        </div>
        <div className={"panel"}>
          <h2>{"Assessment services"}</h2>
          <p>{"✓ Patient management and risk assessment"}</p>
          <p className={"muted tiny"}>
            {
              "Review assessment activity, records, and results in one workspace."
            }
          </p>
        </div>
      </div>
      <RiskDistributionChart records={records} administrator={admin} />
      <ResearchRiskDistribution />
      <section className={"panel"}>
        <h2>{"Recent assessments"}</h2>
        {recordsTable(records.slice().reverse().slice(0, 5))}
      </section>
    </>
  );
}
