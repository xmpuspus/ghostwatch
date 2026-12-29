"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ArrowLeft, ChevronLeft, ChevronRight, Link2 } from "lucide-react";
import BeforeAfterSlider from "@/components/satellite/BeforeAfterSlider";
import type { WaybackRelease } from "@/components/satellite/WaybackComparison";
import { useTimelineText } from "@/lib/timeline-text";
import { api } from "@/lib/api";
import {
  CONTRACT_ID, DATA_PATH, SAMPLE_CONTRACT, labelAmount, labelDate, timelineHref, timelineStops,
  type ContractRecord, type TimelineIndex, type TimelineStop,
} from "@/lib/contract-timeline";
import type { VerificationResult } from "@/types/project";

const RadarMap = dynamic(() => import("./RadarMap"), { ssr: false });
const WaybackComparison = dynamic(() => import("@/components/satellite/WaybackComparison"), { ssr: false });

type Loaded = {
  id: string;
  index: TimelineIndex;
  record?: ContractRecord;
  imagery?: VerificationResult;
};

async function read<T>(file: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(file, { signal });
  if (!res.ok) throw new Error(`Unable to read ${file}`);
  return res.json();
}

function Citation({ children, href }: { children: React.ReactNode; href: string }) {
  return <a className="ct-cite" href={href} target="_blank" rel="noreferrer">{children}</a>;
}

function ContractPicker({ id }: { id: string }) {
  const { t } = useTimelineText();
  const [value, setValue] = useState("");
  const [error, setError] = useState(false);
  function submit(event: FormEvent) {
    event.preventDefault();
    const contract = value.trim().toUpperCase();
    if (!CONTRACT_ID.test(contract)) {
      setError(true);
      return;
    }
    setError(false);
    window.history.pushState(null, "", timelineHref(contract));
    setValue("");
  }
  return (
    <form onSubmit={submit} className="ct-picker">
      <label className="sr-only" htmlFor="timeline-id">{t("Contract ID")}</label>
      <input
        id="timeline-id"
        placeholder={t("Enter a contract ID")}
        value={value}
        onChange={(event) => { setValue(event.target.value); setError(false); }}
        maxLength={20}
        autoComplete="off"
        spellCheck={false}
        aria-invalid={error}
      />
      <button type="submit">{t("Open contract")}</button>
      {error && <p role="alert">{t("Use 4–20 letters or digits, such as {id}.", { id: id || SAMPLE_CONTRACT })}</p>}
    </form>
  );
}

export function TimelineLoading() {
  const { t } = useTimelineText();
  return <p role="status">{t("Loading contract timeline…")}</p>;
}

export default function ContractTimeline() {
  const { t, lang } = useTimelineText();
  const params = useSearchParams();
  const requestedId = params.get("id")?.trim().toUpperCase() ?? "";
  const id = CONTRACT_ID.test(requestedId) ? requestedId : "";
  const requestedStop = params.get("at");
  const [result, setResult] = useState<Loaded>();
  const [failed, setFailed] = useState("");
  const [retry, setRetry] = useState(0);
  const [share, setShare] = useState<"copied" | "manual">();
  const stopList = useRef<HTMLElement>(null);
  const data = result?.id === id ? result : undefined;
  const { record, index, imagery } = data ?? {};
  const stops = useMemo(
    () => record && index ? timelineStops(record, index, imagery) : [],
    [record, index, imagery],
  );
  const active = stops.find((stop) => stop.key === requestedStop) ??
    stops.find((stop) => stop.key === "contract");
  const current = active ? stops.indexOf(active) : -1;
  const [releases, setReleases] = useState<WaybackRelease[]>();
  const [releasesFailed, setReleasesFailed] = useState(false);
  const historical = active?.key === "historical";

  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    setFailed("");
    read<TimelineIndex>(`${DATA_PATH}/index.json`, controller.signal)
      .then(async (metadata) => {
        if (metadata.schema !== 1) throw new Error("Unsupported timeline format");
        const filename = `contracts-${id.slice(0, 2)}.json`;
        const shard = Object.hasOwn(metadata.files, filename)
          ? await read<Record<string, ContractRecord>>(`${DATA_PATH}/${filename}`, controller.signal)
          : {};
        const item = Object.hasOwn(shard, id) ? shard[id] : undefined;
        const verified = item?.case
          ? (await api.satellite.cases().catch(() => undefined))?.data.find((row) => row.project_id === id)
          : undefined;
        if (!controller.signal.aborted) {
          setResult({ id, index: metadata, record: item, imagery: verified });
        }
      })
      .catch(() => { if (!controller.signal.aborted) setFailed(id); });
    return () => controller.abort();
  }, [id, retry]);

  useEffect(() => {
    if (!historical || releases) return;
    let active = true;
    setReleasesFailed(false);
    read<{ releases: WaybackRelease[] }>("/data/wayback.json").then(
      (doc) => { if (active) setReleases(doc.releases); },
      () => { if (active) setReleasesFailed(true); },
    );
    return () => { active = false; };
  }, [historical, releases]);

  useEffect(() => setShare(undefined), [id, requestedStop, params]);

  useEffect(() => {
    const list = stopList.current;
    const button = list?.querySelector<HTMLElement>('[aria-current="step"]');
    if (list && button && list.scrollWidth > list.clientWidth) {
      list.scrollLeft = button.offsetLeft - (list.clientWidth - button.offsetWidth) / 2;
    }
  }, [active]);

  function choose(stop: TimelineStop) {
    window.history.pushState(null, "", timelineHref(id, stop.key));
  }

  function chooseRelease(side: "before" | "after", release: string) {
    const url = new URL(window.location.href);
    url.searchParams.set("at", "historical");
    url.searchParams.set(side, release);
    window.history.pushState(null, "", url);
  }

  function repairReleases(before: string, after: string) {
    const url = new URL(window.location.href);
    url.searchParams.set("before", before);
    url.searchParams.set("after", after);
    window.history.replaceState(null, "", url);
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setShare("copied");
    } catch {
      setShare("manual");
    }
  }

  return (
    <>
      <header className="ct-header">
        <Link className="ct-back" href={record ? `/map/?id=${id}` : "/map/"}>
          <ArrowLeft size={16} aria-hidden="true" /> {t("Back to project map")}
        </Link>
        <div className="ct-header-line">
          <h1>{t("Infrastructure Time Machine")}</h1>
          <ContractPicker id={id} />
        </div>
      </header>
      {!id && (
        <div className="ct-empty">
          {requestedId && <p role="alert">{t("That contract ID could not be read.")}</p>}
          <h2>{t("Follow the record of a public works contract.")}</h2>
          <p>{t("Open a project from the map, or enter its contract ID to compare records, imagery and dated observations.")}</p>
          <Link className="ct-action" href={timelineHref(SAMPLE_CONTRACT)}>{t("Open the Capalangan Creek example")}</Link>
        </div>
      )}
      {id && failed === id && (
        <div className="ct-empty" role="alert">
          <p>{t("The evidence for {id} could not load.", { id })}</p>
          <button className="ct-action" onClick={() => setRetry((value) => value + 1)}>{t("Retry")}</button>
        </div>
      )}
      {id && !data && failed !== id && <p role="status">{t("Loading contract {id}…", { id })}</p>}
      {data && !record && (
        <div className="ct-empty">
          <h2>{t("Contract {id} is outside this map snapshot.", { id })}</h2>
          <p>{t("Check the ID or look up the project on the map.")}</p>
        </div>
      )}
      {record && index && active && (
        <>
          <div className="ct-contract">
            <div>
              <p className="ct-id">{id} <span>{record.district}</span></p>
              <h2>{record.title}</h2>
            </div>
            <div className="ct-share">
              <button className="ct-action" onClick={copy}>
                <Link2 size={16} aria-hidden="true" /> {t("Copy this moment")}
              </button>
              {share === "copied" && <p role="status">{t("Link copied")}</p>}
              {share === "manual" && (
                <input
                  aria-label={t("Link to this moment")}
                  readOnly
                  value={window.location.href}
                  onFocus={(event) => event.target.select()}
                />
              )}
            </div>
          </div>
          <div className="ct-workspace">
            <nav className="ct-stops" aria-label={t("Contract timeline")} ref={stopList}>
              {stops.map((stop) => (
                <button
                  key={stop.key}
                  type="button"
                  aria-current={stop === active ? "step" : undefined}
                  data-group={stop.group}
                  onClick={() => choose(stop)}
                >
                  <span>{t(stop.label)}</span>
                  {stop.date && <small>{stop.caption ? `${t(stop.caption)} · ` : ""}{labelDate(stop.date, lang)}</small>}
                </button>
              ))}
            </nav>
            <section className="ct-evidence" aria-labelledby="evidence-title">
              <header className="ct-evidence-header">
                <div>
                  {active.date && <p className="ct-date">{labelDate(active.date, lang)}</p>}
                  <h3 id="evidence-title">{t(active.label)}</h3>
                </div>
                <div className="ct-stepper" aria-label={t("Previous and next evidence")}>
                  <button aria-label={t("Previous evidence")} disabled={current <= 0} onClick={() => choose(stops[current - 1])}>
                    <ChevronLeft aria-hidden="true" size={20} />
                  </button>
                  <button aria-label={t("Next evidence")} disabled={current === stops.length - 1} onClick={() => choose(stops[current + 1])}>
                    <ChevronRight aria-hidden="true" size={20} />
                  </button>
                </div>
              </header>
              {requestedStop && active.key !== requestedStop && (
                <p role="status" className="ct-note">{t("This moment is unavailable for the contract. The budget record is open.")}</p>
              )}
              {active.group === "contract" && <ContractFacts record={record} index={index} stop={active} />}
              {active.group === "satellite" && !historical && imagery && (
                <div className="ct-imagery">
                  <BeforeAfterSlider
                    key={active.key}
                    beforeUrl={imagery.satellite_url_before}
                    afterUrl={imagery.satellite_url_after}
                    beforeDate={imagery.before_date}
                    afterDate={imagery.after_date}
                    height={335}
                    introMotion={false}
                    initialPosition={active.key === "composite-before" ? 80 : 20}
                  />
                  <div className="ct-body">
                    <p>{t("GhostWatch combines Sentinel-2 images over each stated window. The image date is a period, and cloud cover or small structures can hide change.")}</p>
                    <Citation href={index.sources.optical}>{t("Composite method and interpretation")}</Citation>
                  </div>
                </div>
              )}
              {historical && (
                <div className="ct-imagery">
                  {releases && releases.length > 1 && (
                    <WaybackComparison
                      key={id}
                      lat={record.position[1]}
                      lng={record.position[0]}
                      releases={releases}
                      selection={{ before: params.get("before") ?? undefined, after: params.get("after") ?? undefined }}
                      onSelection={chooseRelease}
                      onRepair={repairReleases}
                      intro={false}
                    />
                  )}
                  {releasesFailed && <p className="ct-note" role="alert">{t("The Wayback release list could not load.")}</p>}
                  <div className="ct-body">
                    <Citation href={index.sources.wayback}>Esri World Imagery Wayback</Citation>
                  </div>
                </div>
              )}
              {active.group === "water" && <FloodEvidence record={record} index={index} date={active.date} />}
              {active.group === "review" && <ReviewEvidence record={record} index={index} />}
            </section>
          </div>
          <footer className="ct-footer">
            <p>{t("Map locations come from DPWH planning coordinates. Review imagery, dates and source documents before drawing a conclusion about a site.")}</p>
            <Link href="/methodology/">{t("GhostWatch methodology")}</Link>
          </footer>
        </>
      )}
    </>
  );
}

function ContractFacts({ record, index, stop }: { record: ContractRecord; index: TimelineIndex; stop: TimelineStop }) {
  const { t, lang } = useTimelineText();
  return (
    <div className="ct-body">
      {stop.key !== "contract" && (
        <p className="ct-note">{t("DPWH reports this date in the {date} snapshot. It does not establish when the underlying paperwork was issued.", { date: labelDate(index.dpwhDate, lang) })}</p>
      )}
      <dl className="ct-facts">
        <div><dt>{t("DPWH budget")}</dt><dd>{record.budget == null ? t("Unavailable") : labelAmount(record.budget)}</dd></div>
        <div><dt>{t("Approved budget (ABC), archived")}</dt><dd>{record.archive?.approvedBudget == null ? t("Unavailable") : labelAmount(record.archive?.approvedBudget)}</dd></div>
        <div><dt>{t("Contract value, archived")}</dt><dd>{record.archive?.contractValue == null ? t("Unavailable") : labelAmount(record.archive?.contractValue)}</dd></div>
        <div><dt>{t("Reported disbursement")}</dt><dd>{t("Unavailable")}</dd></div>
        <div><dt>{t("Reported start")}</dt><dd>{record.start ? labelDate(record.start, lang) : t("Unavailable")}</dd></div>
        <div><dt>{t("Reported completion")}</dt><dd>{record.completion ? labelDate(record.completion, lang) : t("Unavailable")}</dd></div>
      </dl>
      <p>{t("The archives capture reported amounts. The dated award notice and a usable disbursement record are unavailable here.")}</p>
      {(record.archive?.start || record.archive?.actualCompletion) && (
        <div>
          {record.archive.start && <p>{t("Start in the archive: {date}.", { date: labelDate(record.archive.start, lang) })}</p>}
          {record.archive.actualCompletion && <p>{t("Actual completion in the archive: {date}.", { date: labelDate(record.archive.actualCompletion, lang) })}</p>}
        </div>
      )}
      {!!record.archive?.conflicts?.length && <p>{t("Archived records disagree on some fields. Those values are withheld.")}</p>}
      <Citation href={`${index.sources.contract}/tree/${index.dpwhRevision}`}>{t("DPWH record via BetterGovPH, {date}", { date: labelDate(index.dpwhDate, lang) })}</Citation>
      {record.archive && <Citation href={index.sources.archive}>{t("Atlas PH archive, {date} export", { date: labelDate(index.archiveDate, lang) })}</Citation>}
    </div>
  );
}

function FloodEvidence({ record, index, date }: { record: ContractRecord; index: TimelineIndex; date?: string }) {
  const { t } = useTimelineText();
  const relation = record.radar?.[index.radarDates.indexOf(date ?? "")];
  if (!relation || !date) {
    return (
      <div className="ct-body">
        <p>{t("This contract point falls outside the published Carina study area ({area}). These passes give no site-specific reading here.", { area: index.radarStudyArea })}</p>
        <Citation href={index.sources.radar}>{t("FloodWatch.PH coverage and method")}</Citation>
      </div>
    );
  }
  const distance = relation[0] >= 1000
    ? `${(relation[0] / 1000).toFixed(1)} km`
    : relation[0] === 0 ? t("under 1 m") : `${relation[0]} m`;
  return (
    <>
      <RadarMap key={date} date={date} position={record.position} nearest={relation} />
      <div className="ct-body">
        <p className="ct-observation">
          {relation[3]
            ? t("A detected-water polygon covers the recorded contract point.")
            : t("Nearest detected water: {distance} from the recorded contract point.", { distance })}
        </p>
        <p>{t("Blue marks water detected by FloodWatch.PH from this Sentinel-1 pass. The ring is a DPWH planning coordinate. Distance is to the closest polygon in the published study area. The Esri basemap provides location context.")}</p>
        <p>{t("Radar captures a single pass. The contract point may differ from the built structure, and the polygons alone cannot establish what the works experienced or caused.")}</p>
        <a className="ct-cite" href={`${DATA_PATH}/carina.geojson`} download="carina.geojson">
          {t("Download Carina GeoJSON")}
        </a>
        <Citation href={index.sources.radar}>{t("FloodWatch.PH, CC BY 4.0. Contains modified Copernicus Sentinel data 2024.")}</Citation>
      </div>
    </>
  );
}

function ReviewEvidence({ record, index }: { record: ContractRecord; index: TimelineIndex }) {
  const { t, lang } = useTimelineText();
  return (
    <div className="ct-body">
      <p>{t("GhostWatch has no linked field inspection report for this contract.")}</p>
      {record.audit?.length ? (
        <ul>
          {record.audit.map((item) => (
            <li key={`${item.date}/${item.url}`}><Citation href={item.url}>{item.publisher}, {labelDate(item.date, lang)}</Citation></li>
          ))}
        </ul>
      ) : (
        <p>{t("The reviewed public audit list from {date} contains no exact contract ID match. That list has limited coverage.", { date: labelDate(index.auditDate, lang) })}</p>
      )}
      <Citation href={index.sources.radar}>{t("FloodWatch.PH source and audit methodology")}</Citation>
    </div>
  );
}
