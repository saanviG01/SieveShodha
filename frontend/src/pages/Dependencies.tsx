import { useState, Fragment } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Head,
  Busy,
  Button,
  Empty,
  api,
  date,
  error,
  toast,
  useData,
} from "../shared";
import { PurposePicker } from "./Firewall";
import { Canvas, Inspector, words } from "./DependencyGraph";
import "../dependencies.css";

const base = "/memory-dependencies/",
  url = "/dependencies/";
const pages = {
  overview: "Overview",
  graph: "Graph",
  lineage: "Lineage",
  impact: "Impact analysis",
  "path-finder": "Path finder",
  timeline: "Timeline",
  consistency: "Consistency",
  history: "History",
};
const href = (page, key) => base + page + (key ? "?root=" + key : "");
function ref(key) {
  const [type, id] = key.split(":");
  return { type, id };
}
function Picker({ label, keyValue, kinds, choose, epoch }) {
  const [type, set] = useState(keyValue?.split(":")[0] || "document"),
    [text, write] = useState(""),
    [page, go] = useState(1);
  const q = useQuery({
    queryKey: [url + "search", epoch, type, text, page],
    gcTime: 0,
    queryFn: async ({ signal }) =>
      (await api.post(url + "search", { type, text, page }, { signal })).data,
  });
  return (
    <div className="tools">
      <b>{label}</b>
      <select
        aria-label={label + " type"}
        value={type}
        onChange={(e) => {
          set(e.target.value);
          go(1);
          write("");
        }}
      >
        {kinds.map((k) => (
          <option key={k} value={k}>
            {words(k)}
          </option>
        ))}
      </select>
      <input
        aria-label={label + " search"}
        placeholder={
          ["document", "source"].includes(type) ? "Name or ID" : "Filter by ID"
        }
        value={text}
        onChange={(e) => {
          write(e.target.value);
          go(1);
        }}
      />
      {q.isError ? (
        <button className="link" onClick={() => q.refetch()}>
          Retry search
        </button>
      ) : (
        <select
          aria-label={label + " record"}
          value={keyValue || ""}
          onChange={(e) => choose(e.target.value)}
        >
          <option value="">
            {q.isLoading
              ? "Searching…"
              : q.data?.items.length
                ? "Choose a record"
                : "No matching records"}
          </option>
          {q.data?.items.map((n) => (
            <option key={n.key} value={n.key}>
              {n.label} · {n.key.split(":")[1].slice(0, 6)}
            </option>
          ))}
        </select>
      )}
      {page > 1 && <button onClick={() => go(page - 1)}>Previous</button>}
      {q.data?.more && <button onClick={() => go(page + 1)}>Next</button>}
    </div>
  );
}
function Bars({ data, title }) {
  const entries = Object.entries<number>(data)
    .filter((x) => x[1])
    .sort((a, b) => b[1] - a[1])
    .slice(0, 10);
  return (
    <section className="card">
      <h2>{title}</h2>
      {entries.length ? (
        <div className="dg-bars">
          {entries.map(([k, v]) => (
            <Fragment key={k}>
              <span>{words(k)}</span>
              <i style={{ width: (100 * v) / entries[0][1] + "%" }} />
              <b>{v}</b>
            </Fragment>
          ))}
        </div>
      ) : (
        <p>No activity in this scope.</p>
      )}
    </section>
  );
}
function History({ epoch }) {
  const [page, set] = useState(1),
    [id, open] = useState("");
  const q = useData(url + "jobs?page=" + page, true, 5000);
  const result = useQuery({
    queryKey: [url + "jobs", id, epoch],
    gcTime: 0,
    enabled: !!id,
    queryFn: async () => (await api.get(url + "jobs/" + id)).data,
  });
  async function act(k, action) {
    try {
      await api.post(url + "jobs/" + k + "/" + action);
      q.refetch();
    } catch (e) {
      toast.error(error(e));
    }
  }
  if (!q.data || q.isError) return <Busy query={q} />;
  return (
    <section className="card stack">
      <h2>Background consistency checks</h2>
      <p>Reopening runs a fresh check with your current permissions.</p>
      {!q.data.length && <Empty>No checks on this page.</Empty>}
      {q.data.map((j) => (
        <div className="tools" key={j.id}>
          <b>{j.status}</b>
          {date(j.created, true)} · Attempt {j.attempts}
          {["Queued", "Running"].includes(j.status) ? (
            <button className="link" onClick={() => act(j.id, "cancel")}>
              Cancel
            </button>
          ) : ["Partial", "Completed"].includes(j.status) ? (
            <button className="link" onClick={() => open(j.id)}>
              Recheck
            </button>
          ) : (
            j.attempts < 3 && (
              <button className="link" onClick={() => act(j.id, "retry")}>
                Retry
              </button>
            )
          )}
        </div>
      ))}
      <div className="tools">
        <button disabled={page === 1} onClick={() => set(page - 1)}>
          Previous
        </button>
        {page}
        <button disabled={q.data.length < 10} onClick={() => set(page + 1)}>
          Next
        </button>
      </div>
      {id &&
        (result.isError || !result.data ? (
          <Busy query={result} />
        ) : (
          <Link to={href("consistency", result.data.nodes[0].key)}>
            {result.data.nodes[0].label} · {result.data.issues.length} issues ·{" "}
            {result.data.coverage.truncated ? "Partial" : "Within limits"}
          </Link>
        ))}
    </section>
  );
}
export default function Dependencies() {
  const loc = useLocation(),
    navigate = useNavigate(),
    params = new URLSearchParams(loc.search);
  const page = loc.pathname.split("/")[2] || "overview",
    root = params.get("root") || "",
    kind = root.split(":")[0];
  const [epoch, bump] = useState(0),
    [dest, target] = useState(params.get("to") || ""),
    [selected, select] = useState(""),
    [chosen, pick] = useState(0);
  const [filter, filterBy] = useState(""),
    [depth, limit] = useState(page === "graph" ? 2 : 8),
    [direction, dir] = useState(
      page === "lineage" || params.has("reverse") ? "reverse" : "forward",
    );
  const [related, relate] = useState(params.has("related")),
    [dismissed, dismiss] = useState(false),
    [current, toggle] = useState(false),
    [rels, relations] = useState<string[]>(
      params.has("citation")
        ? [
            "CITED_BY",
            "EMBEDDED_AS",
            "GENERATED_MEMORY",
            "CONTAINS_CHUNK",
            "EXTRACTED_AS",
            "HAS_VERSION",
            "SNAPSHOT_SOURCE",
          ]
        : [],
    ),
    [types, kinds] = useState<string[]>([]);
  const [start, from] = useState(""),
    [end, to] = useState(""),
    [scenario, simulate] = useState(""),
    [proposal, propose] = useState("");
  const [security, setSecurity] = useState("");
  const recent = useQuery({
    queryKey: [url + "search", epoch, "document", "", 1],
    enabled: !root && page === "overview",
    gcTime: 0,
    queryFn: async ({ signal }) =>
      (await api.post(url + "search", { type: "document" }, { signal })).data,
  });
  const info = useData(url + "overview", true, 15000);
  const body = {
    root: ref(root),
    depth,
    direction,
    related,
    dismissed,
    current,
    relations: rels,
    kinds: types,
    start: start || null,
    end: end || null,
    destination: dest ? ref(dest) : null,
    scenario: scenario || null,
    proposal: scenario === "policy" ? proposal : null,
  };
  const query = useQuery({
    queryKey: [url + "graph", epoch, body],
    enabled:
      !!root &&
      page !== "history" &&
      (scenario !== "policy" || proposal.length === 36),
    gcTime: 0,
    refetchOnWindowFocus: true,
    queryFn: async ({ signal }) =>
      (await api.post(url + "graph", body, { signal })).data,
  });
  const g = query.data,
    meta = info.data;
  async function download(format) {
    try {
      const r = await api.post(url + "export?format=" + format, body, {
        responseType: "blob",
      });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(r.data);
      a.download = "dependencies." + format;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch {
      toast.error("Export unavailable. Check current access.");
    }
  }
  const queue = async () => {
    try {
      await api.post(url + "jobs", body);
      navigate(base + "history");
    } catch (e) {
      toast.error(error(e));
    }
  };
  if (!meta || info.isError) return <Busy query={info} />;
  const focus = (k) => navigate(href(page, k)),
    path = g?.paths[chosen] || g?.paths[0];
  const options =
    {
      document: ["unavailable", "classification"],
      version: ["retire", "classification"],
      memory: ["deactivate"],
      source: ["restrict"],
    }[kind] || [];
  const multi = (label, items, value, set) => (
    <label>
      {label}
      <select
        multiple
        size={4}
        value={value}
        onChange={(e) =>
          set(Array.from(e.target.selectedOptions, (o) => o.value))
        }
      >
        {items.map((x) => (
          <option key={x} value={x}>
            {words(x)}
          </option>
        ))}
      </select>
    </label>
  );
  const render = () => {
    if (!root)
      return page === "overview" ? (
        recent.isError || !recent.data ? (
          <Busy query={recent} />
        ) : (
          <section className="card stack">
            <div className="between">
              <h2>Recent authorized documents</h2>
              <Link to={base + "history"}>
                {meta.queued} queued or running checks
              </Link>
            </div>
            <p>
              Choose a document to see counts and usage for its visible
              dependencies.
            </p>
            {recent.data.items.length ? (
              recent.data.items.map((n) => (
                <div className="tools" key={n.key}>
                  <Link to={href("overview", n.key)}>{n.label}</Link>
                  <small>
                    {n.status} · {n.metadata.classification} ·{" "}
                    {n.metadata.scanner}
                  </small>
                  <Link to={href("graph", n.key)}>Explore graph</Link>
                  <Link to={href("impact", n.key)}>Analyze impact</Link>
                </div>
              ))
            ) : (
              <Empty>
                No matching documents. Choose another record type above.
              </Empty>
            )}
          </section>
        )
      ) : (
        <Empty>Select an authorized record to begin.</Empty>
      );
    if (scenario === "policy" && proposal.length !== 36)
      return <p>Enter a policy revision UUID.</p>;
    if (!g || query.isError) return <Busy query={query} />;
    const impact = g.impact,
      sim = impact.simulation;
    const name = (k) => g.nodes.find((n) => n.key === k)?.label;
    const metrics = {
      Direct: impact.direct,
      Indirect: impact.indirect,
      Memories: impact.counts.memory || 0,
      Generations: impact.counts.generation || 0,
      Retrievals: impact.counts.retrieval || 0,
      Provided: impact.usage.PROVIDED_TO_MODEL || 0,
      "Cited responses": impact.usage.CITED_BY || 0,
      Findings: impact.counts.finding || 0,
      Issues: g.issues.length,
      "Queued checks": meta.queued,
    };
    const counts = (arr, k) =>
      arr.reduce((a, v) => ({ ...a, [k(v)]: (a[k(v)] || 0) + 1 }), {});
    const inspect = (id: string) => {
      select(id);
      requestAnimationFrame(() =>
        document.querySelector(".dg-info")?.scrollIntoView({ block: "center" }),
      );
    };
    const table = (
      <section className="card stack">
        <div className="tools">
          <h2>Records and evidence</h2>
          <select
            aria-label="Security filter"
            value={security}
            onChange={(e) => setSecurity(e.target.value)}
          >
            <option value="">All labels and scan states</option>
            {[
              ...new Set<string>(
                g.nodes
                  .flatMap((n) => [
                    n.metadata.classification,
                    n.metadata.scanner,
                  ])
                  .filter(Boolean),
              ),
            ].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
          <select
            aria-label="Table filter"
            value={filter}
            onChange={(e) => filterBy(e.target.value)}
          >
            <option value="">All records</option>
            {[...new Set<string>(g.nodes.map((n) => n.type))].map((k) => (
              <option key={k}>{k}</option>
            ))}
            <option value="direct">One hop</option>
            <option value="indirect">Multiple hops</option>
            <option value="PROVIDED_TO_MODEL">Delivery</option>
            <option value="CITED_BY">Citations</option>
            <option value="edges">Relationships</option>
          </select>
        </div>
        <div className="dg-scroll">
          <table>
            <thead>
              <tr>
                <th>Record</th>
                <th>Type</th>
                <th>State</th>
                <th>Depth</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {g.nodes
                .filter(
                  (n) =>
                    (!security ||
                      [n.metadata.classification, n.metadata.scanner].includes(
                        security,
                      )) &&
                    (!filter ||
                      filter === n.type ||
                      (filter === "direct" && n.depth === 1) ||
                      (filter === "indirect" && n.depth > 1) ||
                      g.edges.some(
                        (e) => e.relation === filter && e.target === n.key,
                      )),
                )
                .map((n) => (
                  <tr key={n.key}>
                    <td>
                      <button className="link" onClick={() => inspect(n.key)}>
                        {n.label}
                      </button>
                    </td>
                    <td>{words(n.type)}</td>
                    <td>
                      {n.historical ? "Historical · " : ""}
                      {n.status}
                    </td>
                    <td>{n.depth}</td>
                    <td>{date(n.created)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
        {(!filter || filter === "edges") && (
          <div className="dg-scroll">
            <table>
              <thead>
                <tr>
                  <th>Relationship</th>
                  <th>From</th>
                  <th>To</th>
                  <th>Evidence</th>
                </tr>
              </thead>
              <tbody>
                {g.edges.map((e) => (
                  <tr key={e.id}>
                    <td>
                      <button className="link" onClick={() => inspect(e.id)}>
                        {words(e.relation)}
                      </button>
                    </td>
                    <td>{name(e.source)}</td>
                    <td>{name(e.target)}</td>
                    <td>{e.evidence}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    );
    const inspector = (
      <Inspector
        g={g}
        id={selected}
        select={select}
        href={href}
        focus={(k) => navigate(href("graph", k))}
      />
    );
    return (
      <>
        <div className="tools">
          <h2>{g.nodes[0].label}</h2>
          <small>
            {g.nodes.length} records · {g.edges.length} links ·{" "}
            {g.coverage.elapsed_ms} ms
          </small>
          <button className="link" onClick={() => download("json")}>
            Export JSON
          </button>
          <button className="link" onClick={() => download("csv")}>
            Export CSV
          </button>
          <button className="link" onClick={queue}>
            Queue check
          </button>
        </div>
        <div className="dg-note">
          {g.coverage.truncated
            ? "Partial coverage · " + g.coverage.limits.join(", ")
            : "Within selected limits"}{" "}
          · {g.coverage.depth} hops reached. Only authorized records are shown.
          Retrieval and delivery do not establish influence.
        </div>
        {["overview", "impact"].includes(page) && (
          <div className="dep-metrics">
            {Object.entries(metrics).map(([k, v], i) => (
              <button
                key={k}
                className="card"
                onClick={() => {
                  if (i > 7)
                    navigate(href(i === 8 ? "consistency" : "history", root));
                  else {
                    filterBy(
                      [
                        "direct",
                        "indirect",
                        "memory",
                        "generation",
                        "retrieval",
                        "PROVIDED_TO_MODEL",
                        "CITED_BY",
                        "finding",
                      ][i],
                    );
                    document.querySelector(".dg-scroll")?.scrollIntoView();
                  }
                }}
              >
                <small>{k}</small>
                <strong>{v as number}</strong>
              </button>
            ))}
          </div>
        )}
        {sim && (
          <section className="card stack">
            <h2>Hypothetical outcome · {words(sim.scenario)}</h2>
            <b>
              {sim.eligible} currently eligible memories → {sim.projected}{" "}
              projected · {sim.unknown} indeterminate
            </b>
            <p>
              {sim.historical_answers} previously cited responses in scope.
              Classification previews use Restricted. Policy previews assume
              enforcement. Historical evidence stays unchanged. Future answers
              cannot be predicted.
            </p>
          </section>
        )}
        {["overview", "impact"].includes(page) && (
          <div className="dg-charts">
            <Bars title="Recorded scope including root" data={impact.counts} />
            <Bars title="Unique response activity" data={impact.usage} />
            <Bars
              title="Relationships"
              data={counts(g.edges, (e) => e.relation)}
            />
            <Bars
              title="Records created by day"
              data={counts(g.nodes, (n) => n.created.slice(0, 10))}
            />
          </div>
        )}
        {["overview", "impact"].includes(page) && (
          <section className="card stack">
            <h2>Knowledge usage</h2>
            <small>
              Unique requests and published responses in this scope ·{" "}
              {impact.associations} unordered links excluded from impact
            </small>
            {impact.rankings?.length ? (
              <div className="dg-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Record</th>
                      <th>Retrieved</th>
                      <th>Cited</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...impact.rankings]
                      .sort(
                        (a, b) =>
                          b.citations - a.citations ||
                          b.retrievals - a.retrievals,
                      )
                      .map((x) => (
                        <tr key={x.key}>
                          <td>
                            <Link to={href("graph", x.key)}>{name(x.key)}</Link>
                          </td>
                          <td>{x.retrievals}</td>
                          <td>{x.citations}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p>No visible usage records in this neighborhood.</p>
            )}
          </section>
        )}
        {page === "path-finder" &&
          (dest ? (
            g.paths.length ? (
              <section className="card stack">
                <div className="tools">
                  {g.paths.map((p, i) => (
                    <button className="link" key={i} onClick={() => pick(i)}>
                      {i ? "Alternative " + i : "Shortest found"} ·{" "}
                      {p.edges.length} steps
                    </button>
                  ))}
                </div>
                <b>
                  {path.association ? "Includes associations" : "Recorded path"}
                </b>
                {path.edges.map((id, i) => {
                  const e = g.edges.find((e) => e.id === id);
                  return (
                    <button
                      className="link"
                      key={id}
                      onClick={() => select(id)}
                    >
                      {i + 1}. {name(path.nodes[i])} → {name(path.nodes[i + 1])}{" "}
                      · {words(e.relation)} · {e.evidence}
                    </button>
                  );
                })}
              </section>
            ) : (
              <Empty>No authorized path established within these limits.</Empty>
            )
          ) : (
            <p>Select a destination to highlight a path.</p>
          ))}
        {page === "consistency" && (
          <section className="card stack">
            <h2>Provenance review</h2>
            {g.issues.length ? (
              g.issues.map((x, i) => (
                <div key={i}>
                  {x.key} · {x.reason} · {date(x.detected, true)}
                  <p>{x.action}</p>
                </div>
              ))
            ) : (
              <p>No inconsistencies detected in this scope.</p>
            )}
          </section>
        )}
        {page === "timeline" && (
          <section className="card stack">
            {g.timeline.map((x, i) => (
              <Link key={i} to={href("graph", x.key)}>
                {date(x.at, true)} · {words(x.event)} · {name(x.key)}
              </Link>
            ))}
          </section>
        )}
        {page !== "overview" && page !== "timeline" && (
          <>
            <div className="tools">
              <Button disabled={depth >= 8} onClick={() => limit(depth + 1)}>
                Expand one hop
              </Button>
              <button disabled={depth <= 1} onClick={() => limit(depth - 1)}>
                Collapse one hop
              </button>
            </div>
            <div className="dg-layout">
              <Canvas g={g} path={path} select={select} selected={selected} />
              {inspector}
            </div>
          </>
        )}
        {table}
        {selected && ["overview", "timeline"].includes(page) && (
          <details open>
            <summary>Selected record</summary>
            {inspector}
          </details>
        )}
      </>
    );
  };
  return (
    <div className="dep stack">
      <Head
        title="Memory Dependencies"
        sub="Trace recorded origins and downstream use."
      >
        <small>
          {meta.mode} · Revision {meta.revision}
        </small>
      </Head>
      <nav className="tabs" aria-label="Dependency views">
        {Object.entries(pages).map(([k, v]) => (
          <button
            aria-pressed={page === k}
            key={k}
            onClick={() => navigate(href(k, root))}
          >
            {v}
          </button>
        ))}
      </nav>
      <PurposePicker
        onChange={() => {
          bump((x) => x + 1);
          select("");
        }}
      />
      {page === "history" ? (
        <History epoch={epoch} />
      ) : (
        <>
          <section className="card stack">
            <Picker
              label="Root"
              keyValue={root}
              kinds={meta.kinds}
              choose={focus}
              epoch={epoch}
            />
            {page === "path-finder" && (
              <Picker
                label="Destination"
                keyValue={dest}
                kinds={meta.kinds}
                choose={target}
                epoch={epoch}
              />
            )}
            <div className="tools">
              <label>
                Direction
                <select
                  disabled={!!scenario}
                  value={direction}
                  onChange={(e) => dir(e.target.value)}
                >
                  {["forward", "reverse", "both"].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              <label>
                Hops
                <select value={depth} onChange={(e) => limit(+e.target.value)}>
                  {[1, 2, 3, 4, 5, 6, 7, 8].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={current}
                  onChange={(e) => toggle(e.target.checked)}
                />
                Current only
              </label>
              <label>
                <input
                  type="checkbox"
                  disabled={!!scenario}
                  checked={related}
                  onChange={(e) => relate(e.target.checked)}
                />
                Related knowledge
              </label>
              {related && (
                <label>
                  <input
                    type="checkbox"
                    checked={dismissed}
                    onChange={(e) => dismiss(e.target.checked)}
                  />
                  Include dismissed
                </label>
              )}
              <button className="link" onClick={() => bump((x) => x + 1)}>
                Refresh
              </button>
            </div>
            <details className="dg-controls">
              <summary>Filter by type, relationship or activity date</summary>
              <div className="tools">
                {multi("Records", meta.kinds, types, kinds)}
                {multi("Links", meta.relations, rels, relations)}
                <label>
                  From
                  <input
                    type="date"
                    value={start}
                    onChange={(e) => from(e.target.value)}
                  />
                </label>
                <label>
                  Through
                  <input
                    type="date"
                    value={end}
                    onChange={(e) => to(e.target.value)}
                  />
                </label>
                <button
                  onClick={() => {
                    from("");
                    to("");
                    relations([]);
                    kinds([]);
                  }}
                >
                  Clear filters
                </button>
              </div>
              <small>
                Hold Ctrl for multiple selections. Include intermediate types.
                Dates apply to retrieval, response, scan, finding and decision
                records.
              </small>
            </details>
            {page === "impact" &&
              (options.length ? (
                <div className="tools">
                  <label>
                    Simulate
                    <select
                      value={scenario}
                      onChange={(e) => {
                        dir("forward");
                        relate(false);
                        simulate(e.target.value);
                      }}
                    >
                      <option value="">Current state</option>
                      {[
                        ...options,
                        ...(meta.admin && options.includes("classification")
                          ? ["policy"]
                          : []),
                      ].map((x) => (
                        <option value={x} key={x}>
                          {x === "classification"
                            ? "Restricted classification"
                            : words(x)}
                        </option>
                      ))}
                    </select>
                  </label>
                  {scenario === "policy" && (
                    <input
                      placeholder="Policy revision UUID"
                      value={proposal}
                      onChange={(e) => propose(e.target.value)}
                    />
                  )}
                </div>
              ) : (
                <p>
                  Select a document, version, source or memory to simulate
                  availability.
                </p>
              ))}
          </section>
          {render()}
        </>
      )}
    </div>
  );
}
