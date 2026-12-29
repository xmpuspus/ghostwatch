export interface ContractRecord {
  title: string;
  district: string;
  position: [number, number];
  budget: number | null;
  start: string | null;
  completion: string | null;
  case: boolean;
  archive?: {
    approvedBudget?: number;
    contractValue?: number;
    actualCompletion?: string;
    start?: string;
    conflicts?: string[];
  };
  audit?: { date: string; publisher: string; url: string }[];
  /** Metres to the nearest polygon, its longitude and latitude, and intersection. */
  radar?: [number, number, number, boolean][];
}

export interface TimelineIndex {
  schema: number;
  contracts: number;
  dpwhRevision: string;
  dpwhDate: string;
  archiveDate: string;
  auditDate: string;
  radarDates: string[];
  radarStudyArea: string;
  sources: Record<"contract" | "archive" | "radar" | "optical" | "wayback", string>;
  files: Record<string, string>;
}

export interface TimelineStop {
  key: string;
  group: "contract" | "satellite" | "water" | "review";
  label: string;
  date?: string;
  caption?: string;
}

export const DATA_PATH = "/data/timeline";
export const CONTRACT_ID = /^[A-Z0-9]{4,20}$/;
export const SAMPLE_CONTRACT = "19CG0158";

export const labelDate = (value: string, lang: "en" | "tl" = "en") =>
  /^\d{4}-\d{2}-\d{2}$/.test(value)
    ? new Intl.DateTimeFormat(lang === "tl" ? "fil-PH" : "en-PH", { dateStyle: "medium", timeZone: "UTC" }).format(
        new Date(`${value}T00:00:00Z`),
      )
    : value;

const price = new Intl.NumberFormat("en-PH", { style: "currency", currency: "PHP" });
export const labelAmount = (value?: number | null) =>
  value == null ? "Unavailable" : price.format(value);

export function timelineHref(id: string, at?: string) {
  const query = new URLSearchParams({ id });
  if (at) query.set("at", at);
  return `/timeline/?${query}`;
}

export function timelineStops(
  row: ContractRecord,
  index: TimelineIndex,
  imagery?: { before_date: string; after_date: string },
): TimelineStop[] {
  const dates: TimelineStop[] = [];
  if (imagery) {
    dates.push(
      { key: "composite-before", group: "satellite", label: "Earlier composite", date: imagery.before_date },
      { key: "composite-after", group: "satellite", label: "Later composite", date: imagery.after_date },
    );
  }
  if (row.start) {
    dates.push({ key: "start", group: "contract", label: "Reported start", date: row.start });
  }
  if (row.completion) {
    dates.push({
      key: "completion",
      group: "contract",
      label: "Reported completion",
      date: row.completion,
    });
  }
  if (row.radar) {
    dates.push(
      ...index.radarDates.map((date) => ({
        key: `flood-${date}`,
        group: "water" as const,
        date,
        label: "Carina radar pass",
      })),
    );
  }
  if (row.audit?.length) {
    dates.push(
      ...row.audit.map((item, index) => ({
        key: `audit-${index}`,
        group: "review" as const,
        date: item.date,
        label: "Audit reference",
      })),
    );
  }
  dates.sort((a, b) => a.date!.localeCompare(b.date!));
  dates.push({ key: "contract", group: "contract", label: "Budget and contract record", date: index.dpwhDate, caption: "Snapshot" });
  dates.push({ key: "historical", group: "satellite", label: "Historical basemaps" });
  if (!row.radar) dates.push({ key: "flood", group: "water", label: "Flood evidence" });
  dates.push({ key: "audit", group: "review", label: "Inspection and audit coverage" });
  return dates;
}
