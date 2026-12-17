import type { Patient } from "../types/domain";
const PHT_TIME_ZONE = "Asia/Manila";
export const esc = (value: unknown): string => String(value ?? ""); // React escapes text and attributes.
export const pname = (p: Patient): string =>
  [p.first, p.middle, p.last].filter(Boolean).join(" ");
export const T = (): string => new Date().toISOString().slice(0, 10);
export const dt = (value: string): string =>
  new Date(value + "T12:00:00").toLocaleDateString("en-PH", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });

/** Format an ISO timestamp in Philippine Time, regardless of browser location. */
export const phtDateTime = (value: string | Date): string => {
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return "date unavailable";
  return `${date.toLocaleString("en-PH", {
    timeZone: PHT_TIME_ZONE,
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    second: "2-digit",
    hour12: true,
  })} PHT`;
};
export function age(dob: string, today = new Date()): number {
  const birth = new Date(dob + "T12:00:00");
  return (
    today.getFullYear() -
    birth.getFullYear() -
    (today.getMonth() < birth.getMonth() ||
    (today.getMonth() === birth.getMonth() && today.getDate() < birth.getDate())
      ? 1
      : 0)
  );
}
