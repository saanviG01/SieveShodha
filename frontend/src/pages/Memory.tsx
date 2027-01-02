import { PurposePicker } from "./Firewall";
import { Security } from "./Scanner";
import { useState, lazy, Suspense } from "react";
import {
  Link,
  useLocation,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { Search, Copy, FileText, Network, ArrowUpRight } from "lucide-react";
import {
  Head,
  Busy,
  Empty,
  Button,
  Badge,
  api,
  run,
  useData,
  useApp,
  date,
  error,
} from "../shared";
import { MemorySettings } from "./MemoryPanels";
const Graph = lazy(() => import("./MemoryGraph"));
const url = (m) =>
  "/documents/" +
  m.document +
  "?tab=Extracted+Content&vid=" +
  m.version +
  "&offset=" +
  m.start;

function Scores({ scores }) {
  return (
    <div className="tools">
      {Object.entries(scores || {}).map(([k, n]: any) => (
        <span className="memScore" key={k}>
          {
            {
              cosine: "Cosine similarity",
              keyword: "Keyword rank",
              rrf: "RRF score",
            }[k]
          }{" "}
          {n.toFixed(5)}
        </span>
      ))}
    </div>
  );
}
function Tile({ m, detail = false }) {
  const p = m.provenance;
  return (
    <article className="card stack memTile">
      <div className="between">
        <Link to={"/memories/" + m.id}>
          <h2>
            {p.title} · {m.position}.{m.segment + 1}
          </h2>
        </Link>
        <Badge>{m.classification}</Badge>
        <Badge>{m.effective}</Badge>
      </div>
      <small>
        {p.source_name || "No linked source"} · {p.category} · Version{" "}
        {p.version_number} ·{" "}
        {p.first_page ? "Page " + p.first_page + " · " : ""}Sections{" "}
        {p.first_section}–{p.last_section} · Characters {m.start}–{m.end}
      </small>
      {detail&&m.firewall&&<section className="stack"><h3>Memory Firewall</h3><small>Inherited classification · {m.classification} / Purpose · {m.firewall.purpose||"Unset"} / Scanner · {m.firewall.scanner}</small><p>{m.firewall.mode} · Evaluated {m.firewall.evaluated} · Enforced {m.firewall.enforced} · {date(m.firewall.checked,true)}</p><Link to={"/documents/"+m.document+"?tab=Firewall"}>Review document access</Link></section>}
      {m.scores && <Scores scores={m.scores} />}
      <div className="whitespace-pre-wrap">{m.body}</div>
      <div className="tools">
        <Link to={"/memory-dependencies/lineage?root=memory:"+m.id}>View origin</Link>
        <Link to={"/memory-dependencies/graph?root=memory:"+m.id}>View dependencies</Link>
        <Link to={"/memory-dependencies/impact?root=memory:"+m.id}>Analyze impact</Link>
        <Link to={"/response-history?memory=" + m.id}>Response history</Link>
        <Link className="row" to={url(m)}>
          <FileText />
          Original text
        </Link>
        <Link className="row" to={"/memory-explorer?key=" + m.id}>
          <Network />
          Explore
        </Link>
        {(detail || m.scores) && (
          <Button
            variant="outline"
            onClick={() =>
              run(() => navigator.clipboard.writeText(m.body), "Text copied")
            }
          >
            <Copy />
            Copy
          </Button>
        )}
        {!detail && (
          <Link className="row ml-auto" to={"/memories/" + m.id}>
            Details <ArrowUpRight />
          </Link>
        )}
      </div>
    </article>
  );
}

function Filters({ doc = "" }) {
  const docs = useData("/memory-documents"),
    sources = { data: docs.data?.sources };
  return (
    <>
      <label>
        Document
        <select
          aria-label="Document"
          name="document_id"
          key={docs.data?.total}
          defaultValue={doc}
        >
          <option value="">All documents</option>
          {doc && !docs.data?.items.some((d) => d.id === doc) && (
            <option value={doc}>Selected document</option>
          )}
          {docs.data?.items.map((d) => (
            <option value={d.id} key={d.id}>
              {d.title}
            </option>
          ))}
        </select>
      </label>
      <label>
        Source
        <select aria-label="Source" name="source">
          <option value="">All sources</option>
          {sources.data?.map((s) => (
            <option value={s.id} key={s.id}>
              {s.name}
            </option>
          ))}
        </select>
      </label>
    </>
  );
}

function Find({ doc }) {
  const [res, set] = useState<any>(),
    [busy, wait] = useState(false),
    [failure, fail] = useState(""),
    health = useData("/embeddings/status");
  if (!health.data) return <Busy query={health} />;
  const config = health.data.defaults;
  return (
    <div className="stack">
      <form
        className="card stack"
        onReset={() => {
          set(null);
          fail("");
        }}
        onSubmit={async (e) => {
          e.preventDefault();
          const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<
            string,
            string
          >;
          wait(true);
          fail("");
          set(null);
          try {
            set(
              (
                await api.post("/search/" + f.mode, {
                  query: f.query,
                  top_k: +f.top_k,
                  minimum: +f.minimum,
                  sort: f.sort,
                  filters: {
                    document_ids: f.document_id ? [f.document_id] : [],
                    source_ids: f.source ? [f.source] : [],
                    categories: f.category ? [f.category] : [],
                    tag: f.tag,
                    file_type: f.type,
                    date_from: f.from || null,
                    date_to: f.to || null,
                    memory_types: f.kind ? [f.kind] : [],
                  },
                })
              ).data,
            );
          } catch (err) {
            fail(error(err));
          } finally {
            wait(false);
          }
        }}
      >
        {!health.data.installed && (
          <p role="alert">
            Model unavailable. Keyword search is still available.
          </p>
        )}
        <label>
          Search approved knowledge
          <input
            name="query"
            required
            maxLength={1200}
            placeholder="What would you like to find?"
          />
        </label>
        <div className="memFields">
          <label>
            Mode
            <select aria-label="Mode" name="mode" defaultValue={config.mode}>
              {["semantic", "keyword", "hybrid"].map((k) => (
                <option key={k} value={k}>
                  {k[0].toUpperCase() + k.slice(1)}
                </option>
              ))}
            </select>
          </label>
          <Filters doc={doc} />
        </div>
        <details>
          <summary>More filters and ranking</summary>
          <div className="memFields mt-3">
            <label>
              Results
              <input
                name="top_k"
                type="number"
                min={1}
                max={50}
                required
                defaultValue={config.top_k}
              />
            </label>
            <label>
              Minimum cosine similarity
              <input
                type="number"
                min={-1}
                max={1}
                step=".01"
                name="minimum"
                required
                defaultValue={config.minimum}
              />
            </label>
            <label>
              Sort
              <select name="sort">
                <option value="relevance">Relevance</option>
                <option value="date">Newest matches</option>
              </select>
            </label>
            <label>
              Category
              <select name="category">
                <option value="">All categories</option>
                {[
                  "Academic",
                  "Research",
                  "Policies",
                  "Reports",
                  "Technical",
                  "Personal",
                  "Other",
                ].map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </label>
            <label>
              Memory type
              <select name="kind">
                <option value="">All types</option>
                {[
                  "Document Memory",
                  "Knowledge Segment",
                  "Reference Memory",
                ].map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </label>
            <label>
              File type
              <select name="type">
                <option value="">All formats</option>
                <option>pdf</option>
                <option>txt</option>
                <option>docx</option>
              </select>
            </label>
            <label>
              Tag
              <input name="tag" maxLength={80} />
            </label>
            <label>
              Created from
              <input name="from" type="date" />
            </label>
            <label>
              Until
              <input name="to" type="date" />
            </label>
          </div>
        </details>
        <div className="tools">
          <Button disabled={busy}>
            <Search />
            {busy ? "Searching…" : "Search"}
          </Button>
          <Button type="reset" variant="outline" disabled={busy}>
            Clear
          </Button>
          <Link to="/retrieval-logs">Search history</Link>
        </div>
      </form>
      {failure && <p role="alert">{failure}</p>}
      {res && (
        <>
          <p role="status">
            {res.total} {res.total === 1 ? "match" : "matches"} ·{" "}
            {res.duration_ms} ms
          </p>
          {!res.total && <Empty>No matching active memories</Empty>}
          {res.items.map((m) => (
            <Tile m={m} key={m.id} />
          ))}
        </>
      )}
    </div>
  );
}

function Facts({ data }) {
  return (
    <dl className="memFields">
      {Object.entries(data).map(([k, v]) => (
        <div key={k}>
          <dt>{k.replaceAll("_", " ")}</dt>
          <dd>
            {v == null
              ? "—"
              : typeof v === "object"
                ? JSON.stringify(v)
                : String(v)}
          </dd>
        </div>
      ))}
    </dl>
  );
}
function LogRow({ r }) {
  const [open, toggle] = useState(false),
    q = useData("/retrieval-logs/" + r.id + "/results", open);
  return (
    <>
      <div className="between">
        <h3>
          {r.mode} · {r.count} results · {r.by}
        </h3>
        <small>
          {date(r.created, true)} · {r.duration_ms} ms
        </small>
      </div>
      <div className="tools">
        <Button variant="outline" onClick={() => toggle(!open)}>
          Ranked results
        </Button>
        <Link to={"/response-history?retrieval=" + r.id}>
          Related responses
        </Link>
        {r.personal && (
          <Button
            variant="ghost"
            onClick={() =>
              run(
                () => api.delete("/search/history/" + r.id),
                "Hidden from history",
              )
            }
          >
            Hide
          </Button>
        )}
      </div>
      {open &&
        (q.data ? (
          <>
            <Facts data={r.params} />
            {q.data.map((x) => (
              <Link key={x.id} to={"/memories/" + x.memory}>
                #{x.rank} · {x.memory}
                <Scores scores={x.scores} />
              </Link>
            ))}
          </>
        ) : (
          <Busy query={q} />
        ))}
    </>
  );
}

function HistoryFilters({ logs }) {
  const { u } = useApp();
  const users = useData("/users", u.admin);
  const docs = useData("/memory-documents");
  return (
    <>
      {logs ? (
        <>
          <label>
            Document
            <select name="document_id">
              <option value="">All documents</option>
              {docs.data?.items.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.title}
                </option>
              ))}
            </select>
          </label>
          <label>
            Sort by
            <select name="sort">
              <option value="recent">Most recent</option>
              <option value="slowest">Slowest first</option>
              <option value="fastest">Fastest first</option>
            </select>
          </label>
        </>
      ) : (
        <>
          <label>
            Event or title
            <input name="q" placeholder="e.g. Activated" maxLength={120} />
          </label>
          <Filters />
        </>
      )}
      {u.admin && (
        <label>
          Requester
          <select name="actor">
            <option value="">{logs ? "My requests" : "All users"}</option>
            {users.data?.items.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name} · {r.email}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        From (UTC)
        <input type="date" name="start" />
      </label>
      <label>
        Through (UTC)
        <input type="date" name="end" />
      </label>
    </>
  );
}
function Feed({ path, doc = "", filter = true }) {
  const [table, showTable] = useState(false);
  const [p, turn] = useState(1),
    [params, apply] = useState(doc ? "document_id=" + doc : "");
  const library = path === "/memories",
    jobs = path === "/embedding-jobs",
    logs = path.startsWith("/retrieval-logs"),
    timeline = path === "/memory-timeline";
  const q = useData(
    path + (path.includes("?") ? "&" : "?") + "p=" + p + "&" + params,
    true,
    jobs ? 3000 : library ? 5000 : false,
  );
  return (
    <div className="stack">
      {filter && (library || jobs || logs || timeline) && (
        <form
          className="card tools"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new URLSearchParams();
            new FormData(e.currentTarget).forEach((v, k) => {
              if (v) f.set(k, String(v));
            });
            apply(f.toString());
            turn(1);
          }}
        >
          {library && (
            <>
              <label>
                Find memory
                <input name="q" placeholder="Title or text" />
              </label>
              <Filters doc={doc} />
            </>
          )}
          {(timeline || logs) && <HistoryFilters logs={logs} />}
          {!timeline && (
            <label>
              {logs ? "Mode" : "Status"}
              <select
                aria-label={logs ? "Mode" : "Status"}
                name={logs ? "mode" : "status"}
              >
                <option value="">All</option>
                {(library
                  ? ["Active", "Blocked", "Superseded", "Inactive", "Archived"]
                  : jobs
                    ? [
                        "Queued",
                        "Processing",
                        "Completed",
                        "Cancelled",
                        "Failed",
                      ]
                    : ["semantic", "keyword", "hybrid"]
                ).map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
            </label>
          )}
          <Button>Apply filters</Button>
          {library && (
            <Button
              type="button"
              variant="outline"
              onClick={() => showTable(!table)}
            >
              {table ? "Card view" : "Table view"}
            </Button>
          )}
          {logs && (
            <a href={"/api/v1/retrieval-logs/export?" + params}>Export CSV</a>
          )}
        </form>
      )}
      {!q.data ? (
        <Busy query={q} />
      ) : (
        <>
          {!q.data.total && (
            <Empty>
              {library
                ? "No memories here. Generate memory from an approved document."
                : "No records yet"}
            </Empty>
          )}
          {library && table && q.data.total > 0 ? (
            <div className="card scroll">
              <table>
                <thead>
                  <tr>
                    {[
                      "Memory",
                      "Source",
                      "Version",
                      "Status",
                      "Embeddings",
                      "Created",
                      "Retrievals",
                    ].map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {q.data.items.map((m) => (
                    <tr key={m.id}>
                      <td>
                        <Link to={"/memories/" + m.id}>
                          {m.provenance.title} · {m.position}.{m.segment + 1}
                        </Link>
                      </td>
                      <td>{m.provenance.source_name || "Unlinked"}</td>
                      <td>{m.provenance.version_number}</td>
                      <td>
                        <Badge>{m.effective}</Badge>
                      </td>
                      <td>{m.embedding}</td>
                      <td>{date(m.created)}</td>
                      <td>{m.hits}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            q.data.items.map((r) =>
              library ? (
                <Tile key={r.id} m={r} />
              ) : (
                <article className="card stack memTile" key={r.id}>
                  {jobs ? (
                    <>
                      <div className="between">
                        <Link to={"/documents/" + r.document}>
                          {r.filename} · v{r.number}
                        </Link>
                        <Badge>{r.status}</Badge>
                      </div>
                      <progress
                        aria-label="Completed segments"
                        max={r.total || 1}
                        value={r.done}
                      />
                      <p>
                        {r.stage} · {r.done}/{r.total} segments · Attempt{" "}
                        {r.attempts} · {r.by}
                      </p>
                      <details>
                        <summary>Job details</summary>
                        <Facts
                          data={{
                            id: r.id,
                            queued: date(r.created, true),
                            started: date(r.started, true),
                            finished: date(r.finished, true),
                            revision: r.settings.revision,
                            batch: r.settings.batch,
                          }}
                        />
                      </details>
                      <div className="tools">
                        <Link to={"/memory-library?document_id=" + r.document}>
                          View memories
                        </Link>
                        {r.status !== "Completed" && (
                          <Button
                            variant="outline"
                            onClick={() =>
                              run(() =>
                                api.post(
                                  path +
                                    "/" +
                                    r.id +
                                    (["Cancelled", "Failed"].includes(r.status)
                                      ? "/retry"
                                      : "/cancel"),
                                ),
                              )
                            }
                          >
                            {["Cancelled", "Failed"].includes(r.status)
                              ? "Retry"
                              : "Cancel"}
                          </Button>
                        )}
                      </div>
                    </>
                  ) : logs ? (
                    <LogRow r={r} />
                  ) : (
                    <div className="between">
                      <div>
                        <Link
                          to={
                            r.memory
                              ? "/memories/" + r.memory
                              : "/documents/" + r.document
                          }
                        >
                          {r.title}
                        </Link>
                        <h3>{r.action}</h3>
                        {r.memory && (
                          <Link to={"/response-history?memory=" + r.memory}>
                            Linked responses
                          </Link>
                        )}
                      </div>
                      <p>
                        {r.by} · {date(r.created, true)}
                      </p>
                    </div>
                  )}
                </article>
              ),
            )
          )}
          {q.data.total > 10 && (
            <div className="tools">
              <Button disabled={p === 1} onClick={() => turn(p - 1)}>
                Previous
              </Button>
              {p} / {Math.ceil(q.data.total / 10)}
              <Button
                disabled={p * 10 >= q.data.total}
                onClick={() => turn(p + 1)}
              >
                Next
              </Button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function Detail({ id }) {
  const path = "/memories/" + id,
    q = useData(path),
    m = q.data,
    versions = useData(path + "/versions");
  if (!m) return <Busy query={q} />;
  return (
    <div className="stack">
      <Tile m={m} detail />
      <div className="tools">
        {(m.status === "Archived" || m.status === "Superseded"
          ? []
          : [
              m.status === "Active" ? "deactivate" : "activate",
              "archive",
              "re-embed",
            ]
        ).map((a) => (
          <Button
            variant="outline"
            key={a}
            disabled={a === "activate" && !m.eligibility.eligible}
            onClick={() => {
              if (
                a !== "archive" ||
                confirm("Archive this memory permanently?")
              )
                run(
                  () => api.post(path + "/" + a),
                  a === "re-embed" ? "Job queued" : "Memory updated",
                );
            }}
          >
            {a[0].toUpperCase() + a.slice(1)}
          </Button>
        ))}
      </div>
      <section className="card stack">
        <h2>Governance</h2>
        <Security document={m.document} version={m.version} memory={m.id} />
        <Facts
          data={{
            review: m.review,
            security: m.scan,
            integrity: m.integrity,
            embedding: m.embedding,
            eligibility: m.eligibility.eligible
              ? "Eligible"
              : m.eligibility.reasons.map((x) => x.message).join(", "),
            retrievals: m.hits,
            created: date(m.created, true),
            last_retrieval: date(m.retrieved, true),
            type: m.kind,
          }}
        />
      </section>
      <details className="card">
        <summary>Source and provenance</summary>
        <Facts
          data={{
            ...m.provenance,
            document: m.document,
            version_id: m.version,
            content: m.content,
            chunk: m.chunk,
            segment: m.segment,
            memory_hash: m.digest,
          }}
        />
      </details>
      <details className="card">
        <summary>Embedding information</summary>
        <Facts data={{ ...m.configuration, ...m.model }} />
      </details>
      <section className="card stack">
        <h2>Version history</h2>
        {versions.data?.map((v) => (
          <details key={v.id}>
            <summary>
              Embedding v{v.number} · {date(v.created, true)} ·{" "}
              {v.active ? "Current" : "Historical"}
            </summary>
            <Facts data={{ ...v.model, generation: v.id, job: v.job }} />
          </details>
        ))}
        <Link to={"/documents/" + m.document + "?tab=Version+History"}>
          Compare document revisions
        </Link>
      </section>
      <h2>Activity</h2>
      <Feed path={path + "/timeline"} filter={false} />
      <h2>Retrieval history</h2>
      <Feed path={"/retrieval-logs?memory=" + id} filter={false} />
    </div>
  );
}
function Models() {
  const q = useData("/embeddings/models", true, 10000),
    h = useData("/embeddings/status", true, 10000);
  return (
    <div className="stack">
      <section className="card stack">
        <h2>Local inference</h2>
        <p>
          Worker {h.data?.worker ? "online" : "offline"} · pgvector{" "}
          {h.data?.vector}
        </p>
        {q.data?.map((m) => (
          <div key={m.id}>
            <Facts
              data={{
                ...m.info,
                current_vectors: m.current_vectors,
                historical_vectors: m.historical_vectors,
                vector_storage_bytes: m.vector_bytes,
                last_generation: date(m.last_generation, true),
                status: h.data?.worker ? m.status : "Offline",
                loaded: m.loaded,
                heartbeat: m.heartbeat,
              }}
            />
            <Button
              className="mt-4"
              onClick={() =>
                run(
                  () => api.post("/embeddings/models/" + m.id + "/validate"),
                  "Local query model validated",
                )
              }
            >
              Validate model
            </Button>
          </div>
        ))}
      </section>
      <MemorySettings />
    </div>
  );
}
export default function MemoryPage() {
  const [generation, setGeneration] = useState(0);
  const { pathname } = useLocation(),
    { id } = useParams(),
    [params] = useSearchParams(),
    doc = params.get("document_id") || "";
  return (
    <div className="memory">
      <Head
        title={
          id
            ? "Memory details"
            : pathname
                .slice(1)
                .split("-")
                .map((w) => w[0].toUpperCase() + w.slice(1))
                .join(" ")
        }
        sub={
          pathname === "/semantic-search"
            ? "Find source passages in active memories. Similarity measures relevance, not accuracy."
            : pathname === "/retrieval-logs"
              ? "Review ranked results and timings. Query text is never stored."
              : "Trace knowledge back to its document and version."
        }
      />
      <PurposePicker onChange={() => setGeneration((v) => v + 1)} />
      <div key={generation}>
        {id ? (
          <Detail id={id} />
        ) : pathname === "/semantic-search" ? (
          <Find doc={doc} />
        ) : pathname === "/memory-explorer" ? (
          <Suspense fallback={<Busy />}>
            <Graph focus={params.get("key") || ""} />
          </Suspense>
        ) : pathname === "/embedding-models" ? (
          <Models />
        ) : (
          <Feed
            path={pathname === "/memory-library" ? "/memories" : pathname}
            doc={doc}
          />
        )}
      </div>
    </div>
  );
}
