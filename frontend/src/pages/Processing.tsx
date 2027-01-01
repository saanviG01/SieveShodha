import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { RefreshCw, Copy, ArrowDownUp, Clock3 } from "lucide-react";
import {
  api,
  run,
  toast,
  useData,
  useApp,
  Head,
  Busy,
  Button,
  Badge,
  bytes,
  date,
  Empty,
  Icon,
  Modal,
  Confirm,
  Select,
  useFilter,
  Pager,
} from "../shared";

export const states = [
  "Queued",
  "Processing",
  "Completed",
  "Partially Completed",
  "Failed",
  "Cancelled",
];
export const results = [
  "Not Checked",
  "Match",
  "Mismatch",
  "File Missing",
  "Check Failed",
];
export const pathFor = (v, tab = "Overview") =>
  "/documents/" +
  v.document +
  "?vid=" +
  (v.version || v.id) +
  "&tab=" +
  encodeURIComponent(tab);
export function copy(text) {
  return navigator.clipboard.writeText(text).then(
    () => toast.success("Copied"),
    () => toast.error("Clipboard unavailable"),
  );
}
export function Hash({ value }: any) {
  return value ? (
    <div className="row digest">
      <details>
        <summary>{value.slice(0, 12)}…</summary>
        <code>{value}</code>
      </details>
      <Icon label="Copy fingerprint" onClick={() => copy(value)}>
        <Copy />
      </Icon>
    </div>
  ) : (
    <>No baseline</>
  );
}
export function Properties({ data }: any) {
  return (
    <dl className="properties">
      {Object.entries(data || {}).map(([key, value]: any) => (
        <div className="line" key={key}>
          <dt>{key.replaceAll("_", " ")}</dt>
          <dd>
            {value === null || value === "" ? (
              "—"
            ) : typeof value === "object" ? (
              <Properties data={value} />
            ) : (
              String(value)
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}
export function VerifyButton({ v }: any) {
  return (
    <Button
      variant="outline"
      onClick={() =>
        run(async () => {
          const r = await api.post(
            "/documents/" + v.document + "/integrity/verify?vid=" + v.id,
          );
          toast(r.data.result);
        }, "Integrity check recorded")
      }
    >
      Verify File Integrity
    </Button>
  );
}
export function Metrics({ data }: any) {
  return (
    <div className="metrics">
      {Object.entries(data).map(([label, n]: any) => (
        <div className="card" key={label}>
          <small>{label}</small>
          <strong>{n}</strong>
        </div>
      ))}
    </div>
  );
}
function Filters({ f, refresh, jobs = false, integrity = false }: any) {
  const { u } = useApp();
  return (
    <div className="filters">
      <input
        aria-label="Search records"
        placeholder={jobs ? "Search documents" : "Document or source"}
        {...f.props("q")}
      />
      {(!jobs || u.admin) && (
        <input
          aria-label="Filter by user"
          placeholder={jobs ? "Requested by" : "Uploaded by"}
          {...f.props("by")}
        />
      )}
      {jobs && (
        <>
          <Select
            label="Processing status"
            all="All statuses"
            values={states}
            {...f.props("status")}
          />
          <Select
            label="Job type"
            all="All jobs"
            values={["Upload", "Backfill", "Restore", "Reprocess", "Retry"]}
            {...f.props("kind")}
          />
        </>
      )}
      {integrity && (
        <Select
          label="Integrity"
          all="All results"
          values={results}
          {...f.props("integrity")}
        />
      )}
      <input type="date" aria-label="Date" {...f.props("day")} />
      <Button
        variant="outline"
        onClick={() => f.update({ asc: !f.filters.asc })}
      >
        <ArrowDownUp />
        {f.filters.asc ? "Oldest" : "Newest"}
      </Button>
      <Icon label="Refresh" onClick={() => refresh()}>
        <RefreshCw />
      </Icon>
    </div>
  );
}
function Events({ id }) {
  const f = useFilter(),
    query = useData(
      "/processing/jobs/" + id + "/events?" + f.query,
      true,
      4000,
    );
  return query.data ? (
    <>
      {query.data.items.map((e) => (
        <div key={e.id} className="between line">
          {e.message}
          <small>{date(e.created, true)}</small>
        </div>
      ))}
      <Pager total={query.data.total} f={f} />
    </>
  ) : (
    <Busy query={query} />
  );
}
function Job({ id, close }) {
  const query = useData("/processing/jobs/" + id, true, 3500),
    r = query.data;
  return (
    <Modal title="Job details" close={close}>
      {!r ? (
        <Busy query={query} />
      ) : (
        <>
          <Link to={pathFor(r)}>
            {r.filename} · v{r.number}
          </Link>
          <Properties
            data={{
              id,
              status: r.status,
              stage: r.stage,
              error: r.error,
              attempts: r.attempts,
              heartbeat: r.heartbeat,
              configuration: r.settings,
            }}
          />
          <Events id={id} />
        </>
      )}
    </Modal>
  );
}
export function Queue({ v = null as any }) {
  const [params, setParams] = useSearchParams(),
    [selected, set] = useState(params.get("job") || ""),
    [cancel, ask] = useState(""),
    f = useFilter(),
    counts = useData("/processing/statistics", !v, 4500),
    query = useData(
      (v
        ? "/documents/" + v.document + "/processing-history?vid=" + v.id + "&"
        : "/processing/jobs?") + f.query,
      true,
      3000,
    ),
    rows = query.data?.items;
  return (
    <>
      {!v && (
        <>
          <Head
            title="Processing Queue"
            sub="Track extraction, retries and cancellations."
          >
            <span className="row">
              <Clock3 /> Updates every 3 seconds
            </span>
          </Head>
          {counts.data && (
            <Metrics
              data={{
                "Total jobs": Object.values<number>(counts.data).reduce(
                  (a: number, b: number) => a + b,
                  0,
                ),
                ...Object.fromEntries(
                  states.map((k) => [k, counts.data[k] || 0]),
                ),
              }}
            />
          )}
        </>
      )}
      <section className="card">
        <Filters f={f} jobs refresh={query.refetch} />
        {!rows ? (
          <Busy query={query} />
        ) : !rows.length ? (
          <Empty>No processing jobs found.</Empty>
        ) : (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "Document / job",
                    "Stage",
                    "Status",
                    "Actions",
                    "Type",
                    "Requested by",
                    "Queued",
                    "Started",
                    "Finished",
                    "Duration",
                    "Retries",
                  ].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <Link to={pathFor(r)}>
                        {r.filename} · v{r.number}
                      </Link>
                      <small title={r.id}>{r.id.slice(0, 12)}</small>
                    </td>
                    <td>
                      {r.cancel && r.status === "Processing"
                        ? "Cancelling"
                        : r.stage}
                      {r.status === "Processing" && (
                        <progress aria-label="Processing" />
                      )}
                      {r.error && <small>{r.error}</small>}
                    </td>
                    <td>
                      <Badge>{r.status}</Badge>
                    </td>
                    <td>
                      <div className="row">
                        <button className="link" onClick={() => set(r.id)}>
                          Details
                        </button>
                        {["Failed", "Cancelled"].includes(r.status) ? (
                          <button
                            className="link"
                            onClick={() =>
                              run(
                                () =>
                                  api.post(
                                    "/processing/jobs/" + r.id + "/retry",
                                  ),
                                "Retry queued",
                              )
                            }
                          >
                            Retry
                          </button>
                        ) : (
                          states.slice(0, 2).includes(r.status) && (
                            <button
                              disabled={r.cancel}
                              onClick={() => ask(r.id)}
                            >
                              Cancel
                            </button>
                          )
                        )}
                        {r.stage === "Awaiting start" && (
                          <button
                            onClick={() =>
                              run(
                                () =>
                                  api.post(
                                    "/documents/" +
                                      r.document +
                                      "/process?vid=" +
                                      r.version,
                                  ),
                                "Released",
                              )
                            }
                          >
                            Start
                          </button>
                        )}
                      </div>
                    </td>
                    <td>{r.kind}</td>
                    <td>{r.by}</td>
                    {[r.created, r.started, r.finished].map((d, i) => (
                      <td key={i}>{d ? date(d, true) : "—"}</td>
                    ))}
                    <td>
                      {r.finished && r.started
                        ? (
                            (Date.parse(r.finished) - Date.parse(r.started)) /
                            1000
                          ).toFixed(1) + " s"
                        : "—"}
                    </td>
                    <td>{Math.max(0, r.attempts - 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {rows && <Pager f={f} total={query.data.total} />}
      </section>
      {selected && (
        <Job
          id={selected}
          close={() => {
            set("");
            if (params.has("job")) setParams({});
          }}
        />
      )}
      {cancel && (
        <Confirm
          title="Cancel processing?"
          detail="Existing results and the original file will be retained."
          close={() => ask("")}
          action={() => api.post("/processing/jobs/" + cancel + "/cancel")}
        />
      )}
    </>
  );
}

export function Versions({ mode = "Document Versions", document = "" }) {
  const integrity = mode === "Integrity Monitor",
    origin = mode === "Provenance Explorer",
    f = useFilter(),
    query = useData(
      (document ? "/documents/" + document : "") + "/versions?" + f.query,
      true,
      10000,
    ),
    rows = query.data?.items,
    [restore, ask] = useState<any>();
  return (
    <>
      {!document && (
        <Head
          title={mode}
          sub={
            integrity
              ? "Check stored files against their original SHA-256 baselines."
              : origin
                ? "Trace a source snapshot through extraction to its chunks."
                : "Search retained revisions and compare their contents."
          }
        />
      )}
      <section className="card">
        <Filters f={f} refresh={query.refetch} integrity={integrity} />
        {!rows ? (
          <Busy query={query} />
        ) : !rows.length ? (
          <Empty>No versions found.</Empty>
        ) : (
          rows.map((v) => (
            <article key={v.id} className="line version">
              <div>
                <Link
                  to={pathFor(
                    v,
                    origin
                      ? "Provenance"
                      : integrity
                        ? "Integrity"
                        : "Overview",
                  )}
                >
                  {v.title} · v{v.number}
                </Link>{" "}
                {v.current && <Badge>Current</Badge>}
                <p>
                  {v.filename} · {bytes(v.size)} · {v.by} ·{" "}
                  {date(v.created, true)}
                </p>
                {v.notes}
                <small>{v.source_name || "No linked source"}</small>
              </div>
              <div>
                <Badge>{integrity ? v.integrity : v.processing}</Badge>{" "}
                {!integrity && <Badge>{v.review}</Badge>}
                <Hash value={v.sha256} />
                {integrity && v.check && (
                  <>
                    <small>{date(v.check.created, true)} · Recalculated</small>
                    <Hash value={v.check.calculated} />
                  </>
                )}
              </div>
              <div className="tools">
                {integrity ? (
                  <>
                    <VerifyButton v={v} />
                    <Link to={pathFor(v, "Integrity")}>History</Link>
                  </>
                ) : origin ? (
                  <>
                    <Link to={pathFor(v, "Provenance")}>Trace source</Link>
                    <Link to={pathFor(v, "Document Chunks")}>
                      {v.chunks ?? "—"} chunks
                    </Link>
                  </>
                ) : (
                  <>
                    <a
                      href={
                        "/api/v1/documents/" +
                        v.document +
                        "/versions/" +
                        v.id +
                        "/download"
                      }
                    >
                      Download
                    </a>
                    {(!v.current || v.number > 1) && (
                      <Link
                        to={
                          "/documents/" +
                          v.document +
                          "/compare?" +
                          (v.current ? "right" : "left") +
                          "=" +
                          v.id
                        }
                      >
                        Compare
                      </Link>
                    )}
                    {!v.current && (
                      <Button variant="outline" onClick={() => ask(v)}>
                        Restore
                      </Button>
                    )}
                  </>
                )}
              </div>
            </article>
          ))
        )}
        {rows && <Pager f={f} total={query.data.total} />}
      </section>
      {restore && (
        <Confirm
          title={"Restore v" + restore.number + "?"}
          detail="Restoration creates a new current version for review. All previous revisions will be retained."
          action={() =>
            api.post(
              "/documents/" +
                restore.document +
                "/versions/" +
                restore.id +
                "/restore",
            )
          }
          close={() => ask(null)}
        />
      )}
    </>
  );
}

export function ProcessingSettings() {
  const query = useData("/settings/processing"),
    data = query.data;
  const fields: any = {
    chunk_size: ["Target tokens", 1, 4096],
    overlap: ["Overlap tokens", 0, 4095],
    seconds: ["Timeout (seconds)", 5, 600],
    characters: ["Maximum characters", 100, 5000000],
    pages: ["PDF page limit", 1, 2000],
    concurrency: ["Concurrent jobs", 1, 4],
    retries: ["Retry limit", 0, 5],
  };
  return !data ? (
    <Busy query={query} />
  ) : (
    <form
      className="card stack"
      onSubmit={(e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget),
          values: any = Object.fromEntries(form);
        values.automatic = form.has("automatic");
        if (+values.overlap >= +values.chunk_size)
          return toast.error("Overlap must be smaller than the target.");
        run(() => api.put("/settings/processing", values));
      }}
    >
      <h2>Document Processing Settings</h2>
      <p>
        Upload limits and formats are in Application settings. New jobs retain
        their own configuration.
      </p>
      <label className="check">
        <input
          type="checkbox"
          name="automatic"
          defaultChecked={data.automatic}
        />
        Automatically process uploads
      </label>
      <div className="three">
        {Object.entries(fields).map(([key, [label, min, max]]: any) => (
          <label key={key}>
            {label}
            <input
              type="number"
              required
              min={min}
              max={max}
              name={key}
              defaultValue={data[key]}
            />
          </label>
        ))}
        {Object.entries({
          strategy: ["Structure", "Fixed"],
          duplicates: ["Confirm", "Block"],
          integrity: ["Before processing", "Manual"],
        }).map(([key, values]) => (
          <label className="capitalize" key={key}>
            {key}
            <Select
              label={key}
              name={key}
              values={values}
              defaultValue={data[key]}
            />
          </label>
        ))}
      </div>
      <Button>Save processing settings</Button>
    </form>
  );
}
