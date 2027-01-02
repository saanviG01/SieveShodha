import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Activity, ShieldCheck, ScanLine, Plus } from "lucide-react";
import {
  api,
  run,
  useApp,
  useData,
  Head,
  Button,
  Busy,
  Empty,
  Modal,
  Badge,
  date,
  Pager,
  useFilter,
  Select,
} from "../shared";
import "../scanner.css";
const base = "/security-scanner/",
  root = "/scanner/",
  levels = ["Informational", "Low", "Medium", "High", "Critical"],
  states = [
    "Open",
    "Under Review",
    "Confirmed",
    "False Positive",
    "Accepted Risk",
    "Resolved",
  ],
  profiles = ["Full", "Quick", "Targeted"];
function Policy({ x }) {
  return (
    <div className="scan-policy">
      <div className="tools">
        <ShieldCheck />
        <b>{x.mode}</b>
        <Badge>{x.status}</Badge>
        {x.scan && (
          <Link to={base + "scans/" + x.scan}>Scan {x.scan.slice(0, 8)}</Link>
        )}
        <span>
          {x.fresh ? "Current inputs" : "No fresh scan"} ·{" "}
          {x.coverage || "No coverage"} · Risk {x.score ?? "—"}
        </span>
      </div>
      <p>
        {x.allowed
          ? "Scanner permits use subject to existing controls"
          : "Held by scanner"}{" "}
        · {x.reasons.join(" · ") || "Requirements met"}
      </p>
      <small>
        {x.completed && date(x.completed, true)}{" "}
        {Object.entries(x.counts)
          .map(([k, n]) => k + " " + n)
          .join(" · ")}
      </small>
    </div>
  );
}
export function Security({ document, version, memory = "" }) {
  const path = memory
    ? "/memories/" + memory + "/security"
    : "/documents/" + document + "/security?vid=" + version;
  const q = useData(path, true, 5000),
    go = useNavigate();
  if (!q.data || q.isError) return <Busy query={q} />;
  const x = q.data.direct || q.data;
  return (
    <section className="card stack">
      <h2>Security</h2>
      <Policy x={q.data} />
      {memory && (
        <>
          <h3>Direct memory scan</h3>
          {x.scan ? <Policy x={x} /> : <p>No direct scan requested</p>}
        </>
      )}
      <div className="tools">
        <Button
          disabled={["Running", "Queued"].includes(x.status)}
          onClick={() =>
            run(async () => {
              const r = x.scan
                ? await api.post(root + "scans/" + x.scan + "/rescan")
                : await api.post(root + "scans", {
                    document,
                    version,
                    memory: memory || null,
                  });
              go(base + "scans/" + r.data.id);
            }, "Scan requested")
          }
        >
          {x.scan ? "Rescan" : "Run security scan"}
        </Button>
        <Link to={base + "findings?version=" + version}>View findings</Link>
        <Link to={base + "history?version=" + version}>Scan history</Link>
      </div>
    </section>
  );
}
function NewScan({ close, info }) {
  const { u } = useApp(),
    go = useNavigate(),
    f = useFilter(),
    q = useData("/versions?" + f.query);
  const [targets, set] = useState<any[]>([]),
    [profile, type] = useState("Full"),
    [busy, wait] = useState(false);
  const mf = useFilter();
  const mem = useData(
    "/memories?document_id=" + targets[0]?.document + "&" + mf.query,
    targets.length === 1,
  );
  return (
    <Modal close={close} title="New scan">
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          const data = new FormData(e.currentTarget);
          const body = targets.map((x) => ({
            document: x.document,
            version: x.id,
            profile,
            selected: data.getAll("selected"),
            memory: data.get("memory") || null,
          }));
          wait(true);
          run(async () => {
            const bulk = body.length > 1;
            const r = await api.post(
              root + (bulk ? "bulk" : "scans"),
              bulk ? { targets: body } : body[0],
            );
            close();
            go(
              base +
                (bulk ? "history?batch=" + r.data.batch : "scans/" + r.data.id),
            );
          }, "Scan requested").finally(() => wait(false));
        }}
      >
        <input
          placeholder="Search document versions"
          aria-label="Search versions"
          {...f.props("q")}
        />
        {q.data ? (
          <>
            <div className="scan-options">
              {q.data.items.map((x) => (
                <label key={x.id}>
                  <input
                    type={u.admin ? "checkbox" : "radio"}
                    name="target"
                    checked={targets.some((t) => t.id === x.id)}
                    onChange={(e) =>
                      set(
                        !u.admin
                          ? [x]
                          : e.target.checked
                            ? [...targets, x]
                            : targets.filter((t) => t.id !== x.id),
                      )
                    }
                  />
                  {x.filename} · v{x.number} · {x.processing}
                </label>
              ))}
            </div>
            <Pager f={f} total={q.data.total} />
          </>
        ) : (
          <Busy query={q} />
        )}
        <p>
          {targets.length} selected ·{" "}
          {targets.map((x) => x.filename + " v" + x.number).join(", ")}
        </p>
        {targets.length === 1 && (
          <Select
            key={targets[0].id}
            label="Memory"
            name="memory"
            all="Entire version"
            values={(mem.data?.items || [])
              .filter((m) => m.version === targets[0].id)
              .map((m) => ({ id: m.id, name: "Memory " + m.id.slice(0, 8) }))}
          />
        )}
        {targets.length === 1 && mem.data?.total > 10 && (
          <Pager f={mf} total={mem.data.total} />
        )}
        <Select
          label="Scan type"
          values={profiles}
          value={profile}
          onChange={(e) => type(e.target.value)}
        />
        <div className="tools">
          {Object.entries<any>(info.rules).map(([k, r]) => (
            <label key={k}>
              {profile === "Targeted" && (
                <input
                  type="checkbox"
                  disabled={!r.enabled || !r.available}
                  name="selected"
                  value={k}
                />
              )}
              {k}
              {!r.available ? " (unavailable)" : !r.enabled ? " (off)" : ""}
            </label>
          ))}
        </div>
        <small>
          {info.mode} · Limit {info.characters} characters · Required checks
          include {info.required.join(", ")}. Quick omits hidden text and
          conflicts.
        </small>
        <div className="row justify-end">
          <Button type="button" variant="outline" onClick={close}>
            Cancel
          </Button>
          <Button disabled={busy || !targets.length || targets.length > 25}>
            Start scan
          </Button>
        </div>
      </form>
    </Modal>
  );
}
function Rows({ items, find = false }) {
  if (!items.length)
    return <Empty>{find ? "No matching findings" : "No matching scans"}</Empty>;
  return (
    <div className="scan-table">
      <table>
        <thead>
          <tr>
            {(find
              ? [
                  "Finding",
                  "Document",
                  "Detector",
                  "Severity",
                  "Confidence",
                  "Review",
                  "Detected",
                ]
              : [
                  "Document",
                  "Profile",
                  "Progress",
                  "Risk",
                  "Findings",
                  "Requested",
                  "Started",
                  "Duration",
                ]
            ).map((x) => (
              <th key={x}>{x}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((x) => (
            <tr key={x.id}>
              <td data-field="Record">
                <Link to={base + (find ? "findings" : "scans") + "/" + x.id}>
                  {x.title}
                </Link>
                <small className="block">
                  {x.id.slice(0, 8)}{" "}
                  {!find &&
                    " · v" +
                      x.number +
                      (x.current ? "" : " · Historical") +
                      (x.memory ? " · Memory" : "")}
                </small>
              </td>
              {find ? (
                <>
                  <td data-field="Document">
                    {x.doc} · v{x.number}
                  </td>
                  <td data-field="Detector">{x.code}</td>
                  <td data-field="Severity">
                    <Badge>{x.severity}</Badge>
                  </td>
                  <td data-field="Confidence">{x.confidence}</td>
                  <td data-field="Review">{x.status}</td>
                  <td data-field="Detected">{date(x.created, true)}</td>
                </>
              ) : (
                <>
                  <td data-field="Profile">
                    {x.profile}
                    <small className="block">{x.trigger}</small>
                  </td>
                  <td data-field="Progress">
                    <Badge>{x.status}</Badge>
                    {x.status === "Running" && (
                      <small className="block">
                        {x.stage} · {x.progress}%
                      </small>
                    )}
                    <small className="block">{x.result?.coverage}</small>
                  </td>
                  <td data-field="Risk">
                    {x.result?.score ?? "—"} {x.result?.level}
                  </td>
                  <td data-field="Findings">{x.count ?? "—"}</td>
                  <td data-field="Requested">
                    {x.by}
                    <small className="block">{date(x.created, true)}</small>
                  </td>
                  <td data-field="Started">
                    {x.started ? date(x.started, true) : "—"}
                  </td>
                  <td data-field="Duration">
                    {x.result ? x.result.duration_ms + " ms" : "—"}
                  </td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function Overview() {
  const q = useData(root + "overview", true, 7000),
    d = q.data;
  if (!d || q.isError) return <Busy query={q} />;
  return (
    <div className="stack">
      <div className="scan-metrics">
        {Object.entries<any>(d.metrics).map(([k, n]) => (
          <section className="card" key={k}>
            <small>{k}</small>
            <strong>{n}</strong>
          </section>
        ))}
      </div>
      <section className="card">
        <div className="between">
          <h2>Recent scans</h2>
          <Link to={base + "history"}>All history →</Link>
        </div>
        <Rows items={d.recent} />
      </section>
      <div className="scan-charts">
        {Object.entries<any>(d.charts).map(([k, values]) => (
          <section className="card" key={k}>
            <h3>{k}</h3>
            {Object.keys(values).length ? (
              Object.entries<number>(values).map(([label, n]) => (
                <div key={label} className="scan-bar">
                  <span>{label}</span>
                  <meter
                    max={Math.max(...Object.values<number>(values))}
                    value={n}
                    aria-label={label}
                  />
                  <b>{n}</b>
                </div>
              ))
            ) : (
              <p>No observations yet</p>
            )}
          </section>
        ))}
      </div>
      <section className="card">
        <h2>Recent findings awaiting review</h2>
        <Rows items={d.attention} find />
      </section>
      <section className="card">
        <h2>Failed and incomplete scans</h2>
        <Rows items={d.incomplete} />
      </section>
    </div>
  );
}
function Listing({ find = false, active = false, params = {}, info }: any) {
  const f = useFilter({ ...params, active: active || "" }),
    targets = useData(
      "/documents?q=" + encodeURIComponent(f.filters.q || ""),
      find,
    ),
    q = useData(
      root + (find ? "findings" : "scans") + "?" + f.query,
      true,
      4000,
    ),
    sources = useData("/sources", find);
  return (
    <section className="card stack">
      <h2>
        {find ? "Security findings" : active ? "Active scans" : "Scan history"}
      </h2>
      {find ? (
        <div className="tools">
          <input
            placeholder="Find title or document"
            aria-label="Find title or document"
            {...f.props("q")}
          />
          {Object.entries({
            document: (targets.data?.items || []).map((d) => ({
              id: d.id,
              name: d.title,
            })),
            severity: levels,
            code: Object.keys(info.rules),
            status: states,
            profile: profiles,
            source: sources.data || [],
          }).map(([k, list]) => (
            <Select
              key={k}
              label={k}
              all={"Any " + k}
              values={list}
              {...f.props(k)}
            />
          ))}
          {["start", "end"].map((k) => (
            <label key={k}>
              {k}
              <input type="date" {...f.props(k)} />
            </label>
          ))}
          <Select
            label="Sort"
            values={["Recent", "Severity", "Unresolved", "Document"]}
            {...f.props("sort")}
          />
          <label>
            <input
              type="checkbox"
              onChange={(e) => f.update({ current_only: e.target.checked })}
            />{" "}
            Latest jobs only
          </label>
        </div>
      ) : (
        !active && (
          <Select
            label="Status"
            values={[
              "Queued",
              "Running",
              "Partial",
              "Completed",
              "Failed",
              "Cancelled",
              "Superseded",
            ]}
            all="All states"
            {...f.props("status")}
          />
        )
      )}
      {q.data && !q.isError ? (
        <>
          <Rows items={q.data.items} find={find} />
          <Pager total={q.data.total} f={f} />
        </>
      ) : (
        <Busy query={q} />
      )}
    </section>
  );
}
function Scan({ id, info }) {
  const path = root + "scans/" + id,
    q = useData(path, true, 3500),
    x = q.data,
    r = x?.result,
    go = useNavigate(),
    comparison = useData(path + "/comparison", !!r),
    c = comparison.data;
  if (!x || q.isError) return <Busy query={q} />;
  const action = ["Queued", "Running"].includes(x.status)
    ? "cancel"
    : ["Failed", "Partial", "Cancelled"].includes(x.status)
      ? "retry"
      : "rescan";
  return (
    <div className="stack">
      <section className="card stack">
        <div className="between">
          <h2>
            {x.title} · v{x.number}
          </h2>
          <Button
            className="capitalize"
            onClick={() => {
              if (action !== "cancel" || confirm("Cancel this scan?"))
                run(async () => {
                  const { data } = await api.post(path + "/" + action);
                  go(base + "scans/" + data.id);
                }, "Scan updated");
            }}
          >
            {action}
          </Button>
        </div>
        <Rows items={[x]} />
        {x.error && <p role="alert">{x.error}</p>}
        <div className="tools">
          <Link
            to={"/documents/" + x.document + "?tab=Security&vid=" + x.version}
          >
            Document security
          </Link>
          <Link to={base + "history?version=" + x.version}>
            Version history
          </Link>
          {x.memory && <Link to={"/memories/" + x.memory}>Memory</Link>}
        </div>
        <h3>Latest decision for this target</h3>
        <Policy x={x.security} />
        {r && (
          <>
            <h3>Original assessment · {r.verdict}</h3>
            <p>
              Scanner {r.snapshot.scanner} · Rules {x.revision} ·{" "}
              {date(x.finished, true)}
            </p>
            <div className="scan-policy">
              <strong>
                {r.score ?? "Unavailable"} · {r.level}
              </strong>
              <p>
                {r.breakdown.policy} · Peak {r.breakdown.peak} + additional
                categories {r.breakdown.additional} · Maximum 100
              </p>
              <small>
                {Object.entries(r.breakdown.points)
                  .map(([k, v]) => k + " " + v)
                  .join(" · ") || "No contributing evidence"}{" "}
                · Risk prioritizes review and does not establish intent.
              </small>
            </div>
            <div className="scan-table scan-runs">
              <table>
                <thead>
                  <tr>
                    {[
                      "Detector",
                      "Coverage",
                      "Units",
                      "Findings",
                      "Time",
                      "Limits",
                    ].map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {x.runs.map((t) => (
                    <tr key={t.id}>
                      <td data-field="Detector">{t.code}</td>
                      <td data-field="Coverage">{t.status}</td>
                      <td data-field="Units">
                        {t.inspected}/{t.total}
                      </td>
                      <td data-field="Findings">{t.count}</td>
                      <td data-field="Time">{t.duration_ms} ms</td>
                      <td data-field="Limits">{t.limitation}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {c?.previous && (
              <details>
                <summary>Compare with preceding result</summary>
                <Link to={base + "scans/" + c.previous}>
                  Previous rules {c.revision}
                </Link>
                <p>{c.unchanged} unchanged</p>
                {[
                  "added",
                  "absent",
                  "unchecked",
                  "changed",
                  "previous_checks",
                  "current_checks",
                ].map((k) => (
                  <p key={k}>
                    {k.replace("_", " ")} · {c[k].join(", ") || "None"}
                  </p>
                ))}
                <small>Absent findings may still require review.</small>
              </details>
            )}
          </>
        )}
      </section>
      {r && <Listing find info={info} params={{ scan: id }} />}
    </div>
  );
}
const reasons = [
  "Request specialist assessment",
  "Expected business content",
  "Educational example",
  "Approved exception",
  "Remediation verified",
  "Evidence confirmed",
  "Further evidence needed",
];
function Finding({ id }) {
  const { u } = useApp(),
    path = root + "findings/" + id,
    q = useData(path, true, 5000),
    x = q.data;
  if (!x || q.isError) return <Busy query={q} />;
  return (
    <div className="stack">
      <section className="card stack">
        <div className="between">
          <h2>{x.title}</h2>
          <Badge>{x.severity}</Badge>
        </div>
        <p>
          {x.code} v{x.rule.version} · {x.rule.description} · {x.confidence} ·{" "}
          {date(x.created, true)}
        </p>
        <div className="two">
          <div className="scan-policy">
            <Link to={"/documents/" + x.document + "?vid=" + x.version}>
              {x.doc} · v{x.number}
            </Link>
            <p>{x.evidence}</p>
            <p>Category score - {x.points} before combining categories</p>
            <small>
              {Object.entries(x.location)
                .filter(([k, v]) => v != null && !k.startsWith("other"))
                .map(([k, v]) => k + " " + v)
                .join(" · ")}
            </small>
            <p>Source · {x.source || "Missing"}</p>
          </div>
          {x.peer && (
            <div className="scan-policy">
              <Link to={"/documents/" + x.peer_id + "?vid=" + x.related}>
                {x.peer} · v{x.peer_version}
              </Link>
              <p>
                {x.location.other_start != null
                  ? "Characters " +
                    x.location.other_start +
                    "–" +
                    x.location.other_end
                  : "Related content"}
              </p>
            </div>
          )}
        </div>
        <b>{x.rule.recommendation}</b>
        <div className="tools">
          <Link to={"/memory-dependencies/lineage?related=1&root=finding:"+x.id}>View finding dependencies</Link>
          <Link to={"/memory-dependencies/impact?root=version:"+x.version}>Analyze version usage</Link>
          <Link to={base + "scans/" + x.scan}>Scan and score breakdown</Link>
          {x.memory && <Link to={"/memories/" + x.memory}>View memory</Link>}
        </div>
      </section>
      <section className="card stack">
        <h2>Review · {x.status}</h2>
        {(u.admin || x.status === "Open") && (
          <form
            className="tools"
            onSubmit={(e) => {
              e.preventDefault();
              const body = Object.fromEntries(new FormData(e.currentTarget));
              if (
                !u.admin ||
                confirm("Record this decision for this finding only?")
              )
                run(() => api.post(path + "/review", body), "Review recorded");
            }}
          >
            {u.admin ? (
              <>
                <Select
                  name="decision"
                  label="Decision"
                  values={states.filter((k) => k !== x.status)}
                />
                <Select name="reason" label="Reason" values={reasons} />
              </>
            ) : (
              <>
                <input type="hidden" name="decision" value="Under Review" />
                <input type="hidden" name="reason" value={reasons[0]} />
              </>
            )}
            <Button>{u.admin ? "Record decision" : "Request review"}</Button>
          </form>
        )}
        {x.reviews.map((t) => (
          <div key={t.id} className="line">
            <b>
              {t.previous} → {t.decision}
            </b>{" "}
            · {t.reason}
            <p>
              {t.by} · {date(t.created, true)}
            </p>
          </div>
        ))}
      </section>
    </div>
  );
}
function Rule({ code, r, admin }) {
  const path = root + "rules/" + code,
    [open, set] = useState(false),
    f = useFilter(),
    history = useData(path + "/history?" + f.query, open);
  const save = (body) => {
    if (confirm("Changing this rule makes previous scans outdated. Continue?"))
      run(() => api.patch(path, body));
  };
  return (
    <section className="card stack">
      <div className="between">
        <h2 className="capitalize">
          {code} · v{r.version}
        </h2>
        <Badge>
          {!r.available ? "Unavailable" : r.enabled ? "Enabled" : "Disabled"}
        </Badge>
      </div>
      <p>
        {r.description} · {r.severity} ·{" "}
        {r.modified ? date(r.modified, true) : "Built in"}
      </p>
      {admin && (
        <>
          <form
            className="tools"
            onSubmit={(e) => {
              e.preventDefault();
              const v = new FormData(e.currentTarget);
              save({
                enabled: v.has("enabled"),
                severity: v.get("severity"),
                weight: Number(v.get("weight")),
              });
            }}
          >
            <label>
              <input
                type="checkbox"
                name="enabled"
                defaultChecked={r.enabled}
              />{" "}
              Enabled
            </label>
            <Select
              name="severity"
              label="Severity"
              values={levels}
              defaultValue={r.severity}
            />
            <label>
              Weight
              <input
                name="weight"
                type="number"
                required
                min={0}
                max={10}
                defaultValue={r.weight}
              />
            </label>
            <Button>Save rule</Button>
            <Button
              type="button"
              variant="outline"
              onClick={() =>
                save({ severity: r.default, enabled: r.available, weight: 0 })
              }
            >
              Restore defaults
            </Button>
            <button type="button" className="link" onClick={() => set(!open)}>
              Rule history
            </button>
          </form>
          {open &&
            (history.data ? (
              <>
                {history.data.items.map((x) => (
                  <p key={x.id}>
                    v{x.revision} · {date(x.created, true)} ·{" "}
                    {x.data.enabled ? "Enabled" : "Disabled"} ·{" "}
                    {x.data.severity} +{x.data.weight}
                  </p>
                ))}
                <Pager total={history.data.total} f={f} />
              </>
            ) : (
              <Busy query={history} />
            ))}
        </>
      )}
    </section>
  );
}
function Settings({ info }) {
  const q = useData(root + "settings"),
    impact = useData(root + "settings/impact"),
    x = q.data;
  if (!x || q.isError) return <Busy query={q} />;
  return (
    <form
      className="card stack"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget),
          body = { ...x };
        for (const k in x)
          body[k] =
            typeof x[k] === "boolean"
              ? f.has(k)
              : typeof x[k] === "number"
                ? Number(f.get(k))
                : Array.isArray(x[k])
                  ? k === "required"
                    ? f.getAll(k)
                    : String(f.get(k))
                        .split(",")
                        .map((y) => y.trim())
                        .filter(Boolean)
                        .map((y) => (k === "bands" ? Number(y) : y))
                  : f.get(k);
        if (
          confirm(
            "Save policy? Changes to inspection requirements make previous results outdated. Enforcement holds incomplete and outdated knowledge.",
          )
        )
          run(() => api.patch(root + "settings", body));
      }}
    >
      <h2>Scanner policy</h2>
      <div className="scan-policy">
        {impact.data ? (
          <p>
            Enforcing the saved requirements would hold {impact.data.affected}{" "}
            of {impact.data.total} current documents. Save new requirements in
            Monitor first to refresh this preview.
          </p>
        ) : (
          <Busy query={impact} />
        )}
      </div>
      <div className="tools">
        {[
          ["automatic", "Automatic scans"],
          ["verified", "Require verified source"],
          ["notifications", "Notifications"],
        ].map(([k, label]) => (
          <label key={k}>
            <input type="checkbox" name={k} defaultChecked={x[k]} />
            {label}
          </label>
        ))}
      </div>
      <div className="scan-charts">
        {Object.entries({
          mode: ["Monitor", "Enforce"],
          profile: ["Quick", "Full"],
          threshold: levels.slice(1),
        }).map(([k, list]) => (
          <label key={k}>
            {k === "threshold" ? "Review at or above" : k}
            <Select label={k} values={list} defaultValue={x[k]} name={k} />
          </label>
        ))}
        {Object.entries({
          concurrency: [1, 4],
          timeout: [5, 600],
          retries: [0, 4],
          characters: [1000, 2000000],
          similarity: [0.5, 1],
        }).map(([k, [min, max]]) => (
          <label key={k}>
            {k}
            {k === "timeout" ? " (seconds)" : ""}
            <input
              type="number"
              name={k}
              defaultValue={x[k]}
              min={min}
              max={max}
              required
              step={k === "similarity" ? 0.01 : 1}
            />
          </label>
        ))}
      </div>
      <h3>Required checks</h3>
      <div className="tools">
        {Object.keys(info.rules).map((k) => (
          <label key={k}>
            <input
              type="checkbox"
              defaultChecked={x.required.includes(k)}
              name="required"
              value={k}
            />
            {k}
            {!info.rules[k].available ? " (unavailable)" : ""}
          </label>
        ))}
      </div>
      {Object.entries({
        restricted: "Restricted document categories",
        labels: "Organization field labels",
        bands: "Low, medium, high and critical minimum scores",
      }).map(([k, v]) => (
        <label key={k}>
          {v} · comma separated
          <input name={k} defaultValue={x[k].join(", ")} />
        </label>
      ))}
      <Button>Save settings</Button>
    </form>
  );
}
export function Scanner() {
  const { u } = useApp(),
    loc = useLocation(),
    [tab = "overview", id] = loc.pathname.split("/").slice(2),
    [open, set] = useState(false),
    q = useData(root + "detectors", true, 12000),
    h = useData(root + "health", true, 7000),
    info = q.data;
  const tabs = [
    "overview",
    "scans",
    "findings",
    "history",
    "rules",
    ...(u.admin ? ["settings"] : []),
  ];
  return (
    <div className="scanner">
      <Head
        title="Security Scanner"
        sub="Inspect local knowledge and review evidence before use."
      >
        <Button onClick={() => set(true)} disabled={!info}>
          <Plus />
          New scan
        </Button>
      </Head>
      <div className="tools mb-4">
        <Activity />
        {h.data
          ? "Worker " +
            (h.data.online ? "online" : "unavailable") +
            " · Last completed " +
            date(h.data.last, true)
          : "Checking worker"}
        {info && (
          <>
            <ScanLine />
            {info.mode} · {info.revision.slice(0, 8)}
          </>
        )}
      </div>
      <nav className="tabs" aria-label="Security scanner">
        {tabs.map((k) => (
          <Link
            key={k}
            aria-current={k === tab ? "page" : undefined}
            to={base + k}
          >
            {k === "scans" ? "Active scans" : k}
          </Link>
        ))}
      </nav>
      {!info || q.isError ? (
        <Busy query={q} />
      ) : tab === "overview" ? (
        <Overview />
      ) : tab === "findings" && id ? (
        <Finding id={id} />
      ) : tab === "scans" && id ? (
        <Scan id={id} info={info} />
      ) : tab === "rules" ? (
        <div className="stack">
          {Object.entries<any>(info.rules).map(([k, r]) => (
            <Rule key={k + r.version} code={k} r={r} admin={u.admin} />
          ))}
        </div>
      ) : tab === "settings" ? (
        u.admin ? (
          <Settings info={info} />
        ) : (
          <Empty>Administrator permission required</Empty>
        )
      ) : (
        <Listing
          info={info}
          active={tab === "scans"}
          find={tab === "findings"}
          params={Object.fromEntries(new URLSearchParams(loc.search))}
        />
      )}
      {open && <NewScan close={() => set(false)} info={info} />}
    </div>
  );
}
