import { useState, useRef, useEffect } from "react";
import {
  Link,
  useLocation,
  useNavigate,
  useSearchParams,
} from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  BookOpen,
  Plus,
  ArrowUp,
  Square,
  PanelLeft,
  SlidersHorizontal,
  FileText,
  MessagesSquare,
  ShieldCheck,
  ChevronRight,
} from "lucide-react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import sanitize from "rehype-sanitize";
import {
  api,
  client,
  error,
  toast,
  Button,
  Modal,
  Confirm,
  Head,
  Busy,
  date,
  run,
} from "../shared";
import "../ai.css";
import { PurposePicker, selection } from "./Firewall";

const modes = ["hybrid", "semantic", "keyword"];
function usePrivate(path, interval = 0) {
  return useQuery<any>({
    queryKey: [path],
    enabled: !!path,
    gcTime: 0,
    refetchInterval: interval || false,
    refetchOnWindowFocus: true,
    queryFn: async ({ signal }) => (await api.get(path, { signal })).data,
  });
}
const nice = (key) =>
  key.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
function Facts({ data }) {
  return (
    <dl className="aiFacts">
      {Object.entries(data).map(([k, v]: any) => (
        <div key={k}>
          <dt>{nice(k)}</dt>
          <dd>
            {v == null
              ? "Unavailable"
              : typeof v === "boolean"
                ? v
                  ? "Yes"
                  : "No"
                : typeof v === "object"
                  ? JSON.stringify(v)
                  : String(v)}
          </dd>
        </div>
      ))}
    </dl>
  );
}
function Settings({ admin }) {
  const q = usePrivate(admin ? "/llm/models" : "/chat/options"),
    [draft, set] = useState<any>(),
    [result, test] = useState<any>();
  if (!q.data) return <Busy query={q} />;
  const data = draft ?? (admin ? q.data.settings : q.data.preferences);
  return (
    <>
      <Head
        title={admin ? "Language Models" : "AI preferences & privacy"}
        sub={
          admin
            ? "Local text generation · Embedding models are managed separately."
            : "Conversations and evidence are private to your account."
        }
      >
        <Link to="/ai-workspace">AI Assistant</Link>
      </Head>
      <div className="two">
        <section className="card stack">
          <h2>{admin ? "Ollama health" : "Conversation privacy"}</h2>
          {admin ? (
            <>
              <Facts
                data={{
                  ...q.data.info,
                  last_success: q.data.last_success,
                  version: q.data.version,
                }}
              />
              <Button variant="outline" onClick={() => q.refetch()}>
                Refresh model status
              </Button>
              <Button
                disabled={q.isFetching}
                onClick={() =>
                  run(
                    async () => test((await api.post("/llm/test", data)).data),
                    "Inference complete",
                  )
                }
              >
                Test local inference
              </Button>
              {result && <Facts data={result} />}
              <Link to="/ai-usage">Your AI usage</Link>
            </>
          ) : (
            <>
              <p>
                Questions, published answers, references and feedback expire
                together {q.data.retention} days after the latest question.
                Archived chats follow the same policy. Delete a chat to remove
                its contents now.
              </p>
              <p>
                Previous questions can clarify follow-ups. Conversations never
                create memories.
              </p>
              <Link to="/conversations">Manage conversations</Link>
            </>
          )}
        </section>
        <form
          className="card stack"
          onSubmit={(e) => {
            e.preventDefault();
            run(() =>
              api.put(admin ? "/settings/ai" : "/settings/conversations", data),
            );
          }}
        >
          <h2>{admin ? "Generation & retrieval" : "Personal preferences"}</h2>
          {Object.entries(data).map(([k, v]: any) => {
            const change = (x) => set({ ...data, [k]: x });
            return (
              <label key={k}>
                {typeof v === "boolean" ? (
                  <input
                    type="checkbox"
                    checked={v}
                    onChange={() => change(!v)}
                  />
                ) : null}{" "}
                {nice(k)}
                {typeof v === "number" ? (
                  <input
                    type="number"
                    step="any"
                    required
                    value={v}
                    onChange={(e) => change(Number(e.target.value))}
                  />
                ) : typeof v !== "boolean" ? (
                  <select
                    value={v ?? ""}
                    onChange={(e) => change(e.target.value || null)}
                  >
                    {(k === "model"
                      ? [
                          ...new Set([
                            v,
                            ...(q.data.info.installed_models || []),
                          ]),
                        ]
                      : k === "style"
                        ? ["Concise", "Detailed"]
                        : admin
                          ? modes
                          : ["", ...modes]
                    ).map((x: any) => (
                      <option key={x} value={x}>
                        {x || "Application default"}
                      </option>
                    ))}
                  </select>
                ) : null}
              </label>
            );
          })}
          <Button>Save settings</Button>
        </form>
      </div>
    </>
  );
}

function Feedback({ r, close }) {
  return (
    <Modal title="Report an answer" close={close}>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          const body = Object.fromEntries(new FormData(e.currentTarget));
          run(
            () => api.post("/ai/responses/" + r.id + "/feedback", body),
            "Feedback saved",
            close,
          );
        }}
      >
        <small>Response {r.id}</small>
        <label>
          Category
          <select name="category">
            {[
              "Incorrect information",
              "Missing information",
              "Incorrect citation",
              "Irrelevant information",
              "Outdated information",
              "Conflicting information",
              "Other",
            ].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </label>
        <label>
          Description
          <textarea name="comment" maxLength={1500} />
        </label>
        <label>
          Expected answer
          <textarea name="expected" maxLength={1500} />
        </label>
        <label>
          Affected citation
          <select name="citation">
            <option value="">None</option>
            {r.evidence
              .filter((x) => x.cited)
              .map((x) => (
                <option key={x.ref}>{x.ref}</option>
              ))}
          </select>
        </label>
        <Button>Submit feedback</Button>
      </form>
    </Modal>
  );
}
function Evidence({ r, x }) {
  const path = "/documents/" + x.document;
  const mark = r.validation.markers?.find((m) => m.ref === x.ref);
  return (
    <article className="aiEvidence stack">
      <h3>
        {x.ref} · {x.title} · v{x.number}
      </h3>
      <small>
        {x.filename} · {x.source_name || "No linked source"} ·{" "}
        {x.verified ? "Verified" : "Unverified"} · {x.review} · Integrity{" "}
        {x.integrity}
        {x.security && (
          <span className="block">
            Security - {x.security.mode} / {x.security.status} /{" "}
            {x.security.fresh ? "Fresh" : "No current result"} /{" "}
            {x.security.allowed ? "Eligible" : "Restricted"}{" "}
            {x.security.scan && (
              <a href={"/security-scanner/scans/" + x.security.scan}>
                View scan
              </a>
            )}
          </span>
        )}
      </small>
      <div>
        {mark ? (
          <>
            {x.body.slice(0, mark.offset)}
            <mark>{mark.quote}</mark>
            {x.body.slice(mark.offset + mark.quote.length)}
          </>
        ) : (
          x.body
        )}
      </div>
      <small>
        Characters {x.start}–{x.end} · Sections{" "}
        {x.sections.join(", ") || "Unavailable"}{" "}
        {x.pages.length ? " · Pages " + x.pages.join(", ") : ""}
      </small>
      <Facts data={{ method: r.mode, rank: x.rank, ...x.scores }} />
      <div className="tools">
        <Link to={path}>Document & provenance</Link>
        <a href={"/api/v1" + path + "/download"}>Original file</a>
        <Link
          to={
            path +
            "?tab=Extracted+Content&vid=" +
            x.version +
            "&offset=" +
            x.start
          }
        >
          Extracted content
        </Link>
        <Link to={"/memory-dependencies/lineage?root=memory:"+x.id}>Trace memory origin</Link>
        <Link to={"/memories/" + x.id}>Memory details</Link>
        <Link to={"/memory-explorer?key=" + x.id}>Memory Explorer</Link>
        <button
          className="link"
          onClick={() =>
            run(async () => {
              const row = (
                await api.get("/ai/responses/" + r.id)
              ).data.evidence.find((a) => a.id === x.id);
              if (!row) throw Error("Evidence access changed");
              await navigator.clipboard.writeText(row.body);
            }, "Passage copied")
          }
        >
          Copy passage
        </button>
      </div>
    </article>
  );
}
function Inspector({ id, refId, close }) {
  const q = usePrivate("/ai/responses/" + id, 7000),
    [tab, set] = useState(refId ? "Sources" : "Overview"),
    [node, select] = useState("");
  const r = q.data,
    rows = r?.evidence || [],
    cited = rows.filter((x) => x.cited);
  return (
    <Modal title="Response Inspector" close={close}>
      <div className="aiInspector stack">
        <Link to={"/memory-dependencies/lineage?root=response:"+id}>View evidence lineage</Link>
        {cited.map(x=><Link key={x.ref} to={"/memory-dependencies/path-finder?root=response:"+id+"&reverse=1&citation=1&to=version:"+x.version}>View citation path · {x.ref}</Link>)}
        {r?.firewall && (
          <section>
            <h3>Memory Firewall</h3>
            <Facts
              data={{
                ...r.firewall,
                evidence: "Current authorization checked",
              }}
            />
          </section>
        )}
        {!r || q.isError ? (
          <Busy query={q} />
        ) : (
          <>
            <div className="tools">
              {[
                "Overview",
                "Sources",
                "Retrieved",
                "Model context",
                "Validation",
                "Relationships",
                "Performance",
                "Feedback",
                "Activity",
              ].map((k) => (
                <button key={k} aria-pressed={k === tab} onClick={() => set(k)}>
                  {k}
                </button>
              ))}
            </div>
            {tab === "Overview" && (
              <Facts
                data={{
                  status: r.status,
                  response: r.id,
                  conversation: r.chat,
                  previous: r.previous,
                  created: date(r.created, true),
                  model: r.model,
                  digest: r.digest,
                  configuration: r.configuration,
                  template: r.template,
                  mode: r.mode,
                  retrieval: r.retrieval,
                  retrieved: rows.length,
                  selected: rows.filter((x) => x.selected).length,
                  provided: rows.filter((x) => x.provided).length,
                  cited: cited.length,
                  documents: new Set(cited.map((x) => x.document)).size,
                }}
              />
            )}
            {tab === "Sources" && (
              <>
                {!cited.length && <p>No accessible citations.</p>}
                {[...cited]
                  .sort(
                    (a, b) => Number(b.ref === refId) - Number(a.ref === refId),
                  )
                  .map((x) => (
                    <Evidence key={x.id} r={r} x={x} />
                  ))}
              </>
            )}
            {["Retrieved", "Model context"].includes(tab) && (
              <>
                {tab === "Model context" && (
                  <Facts
                    data={{
                      window: r.metrics.window,
                      estimated_input: r.metrics.estimated_input,
                      excluded: rows.filter((x) => !x.provided).length,
                    }}
                  />
                )}
                {rows
                  .filter((x) => tab === "Retrieved" || x.provided)
                  .sort((a, b) =>
                    tab === "Retrieved"
                      ? a.rank - b.rank
                      : Number(a.ref.slice(1)) - Number(b.ref.slice(1)),
                  )
                  .map((x) => (
                    <details key={x.id}>
                      <summary>
                        #{x.rank} {x.title} ·{" "}
                        {x.excluded ||
                          [
                            x.selected && "Selected",
                            x.provided && "Provided",
                            x.cited && "Cited",
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                      </summary>
                      <Evidence r={r} x={x} />
                      <Facts
                        data={{
                          memory: x.id,
                          chunk: x.chunk,
                          version: x.version,
                          generation: x.generation,
                          segment: x.segment,
                          digest: x.digest,
                        }}
                      />
                    </details>
                  ))}
              </>
            )}
            {tab === "Validation" && (
              <>
                <Facts
                  data={{
                    outcome: r.status,
                    exact_quotes: r.validation.markers?.length,
                    limited_context: r.validation.limited,
                  }}
                />
                <p>
                  Checks confirm that each published quote occurs in the
                  referenced passage. Relevance, completeness and factual
                  accuracy require review.
                </p>
              </>
            )}
            {tab === "Relationships" && (
              <>
                <p>
                  Select a node to inspect its identifier. These links record
                  retrieval and citation, not model reasoning.
                </p>
                {rows.map((x) => (
                  <div className="aiGraph" key={x.id}>
                    {Object.entries({
                      Source: x.source,
                      Document: x.document,
                      Version: x.version,
                      Chunk: x.chunk,
                      Memory: x.id,
                      Retrieval: r.retrieval,
                      Response: r.id,
                    })
                      .filter(([, v]) => v)
                      .map(([k, v]: any) => (
                        <button key={k} onClick={() => select(k + " · " + v)}>
                          {k}
                          <ChevronRight />
                        </button>
                      ))}
                    <small>
                      {x.title} · {x.cited ? "Cited" : "Retrieved"}
                    </small>
                  </div>
                ))}
                <p>{node}</p>
              </>
            )}
            {tab === "Performance" && (
              <Facts
                data={{
                  load_ms: null,
                  first_token_ms: null,
                  generation_ms: null,
                  input_tokens: null,
                  output_tokens: null,
                  tokens_per_second: null,
                  ...r.metrics,
                }}
              />
            )}
            {tab === "Feedback" &&
              (r.feedback ? (
                <Facts data={r.feedback} />
              ) : (
                <p>No feedback submitted.</p>
              ))}
            {tab === "Activity" && (
              <>
                {r.events.map((e, i) => (
                  <p key={i}>
                    {date(e.time, true)} · {e.stage}
                  </p>
                ))}
                {r.feedback && (
                  <p>{date(r.feedback.updated, true)} · Feedback submitted</p>
                )}
              </>
            )}
          </>
        )}
      </div>
    </Modal>
  );
}
function Answer({
  r,
  p = {} as Record<string, boolean>,
  send = null as any,
  feedback = true,
}) {
  const [panel, open] = useState(""),
    close = () => open("");
  const vote = (category) =>
    run(
      () => api.post("/ai/responses/" + r.id + "/feedback", { category }),
      "Feedback saved",
    );
  const cited = r.evidence.filter((x) => x.cited);
  return (
    <article className="aiTurn stack">
      <div className="aiQuestion">{r.question}</div>
      <div className="tools">
        <ShieldCheck />
        <b>{r.status}</b>
        {p.timestamps !== false && <small>{date(r.created, true)}</small>}
        {r.previous && <small>Revision of {r.previous.slice(0, 8)}</small>}
        <small>#{r.id.slice(0, 8)}</small>
      </div>
      {r.status === "Insufficient evidence" && (
        <p>
          I couldn’t find enough supporting information in your approved
          knowledge sources to answer this question.
        </p>
      )}
      {r.status === "Citation validation failed" && (
        <p>
          The answer was withheld because its references or quotations could not
          be verified.
        </p>
      )}
      {r.status === "Partial" && (
        <p>Some requested information was unavailable.</p>
      )}
      {r.status === "Conflicting" && (
        <p>Sources disagree. Review the passages below.</p>
      )}
      {r.answer &&
        r.validation.markers.map((m, i) => (
          <div className="aiQuote" key={i}>
            <Markdown
              skipHtml
              remarkPlugins={[remarkGfm]}
              rehypePlugins={[sanitize]}
              allowedElements={[
                "p",
                "strong",
                "em",
                "ul",
                "li",
                "ol",
                "code",
                "pre",
                "table",
                "thead",
                "tbody",
                "tr",
                "td",
                "th",
                "br",
                "blockquote",
              ]}
              unwrapDisallowed
            >
              {m.quote}
            </Markdown>{" "}
            <button className="aiRef" onClick={() => open(m.ref)}>
              [{m.ref.slice(1)}]
            </button>
          </div>
        ))}
      {r.validation.limited && (
        <small>
          Only a subset of retrieved passages fit the selection limits.
        </small>
      )}
      {!!cited.length && (
        <details open={p.expand_sources}>
          <summary>Sources · {cited.length}</summary>
          {cited.map((x) => (
            <button key={x.id} className="aiSource" onClick={() => open(x.ref)}>
              <FileText />
              <span>
                {x.ref} · {x.title} · v{x.number}
                <small>
                  {x.source_name} · {x.body.slice(0, 105)}
                </small>
              </span>
            </button>
          ))}
        </details>
      )}
      {p.metrics && (
        <small>
          {r.model} · {r.metrics.total_ms ?? "Unavailable"} ms
        </small>
      )}
      <div className="tools aiActions">
        <button onClick={() => open("overview")}>Inspect response</button>
        {r.answer && (
          <button
            onClick={() =>
              run(async () => {
                const a = (await api.get("/ai/responses/" + r.id)).data.answer;
                if (!a) throw Error("Evidence unavailable");
                await navigator.clipboard.writeText(a);
              }, "Answer copied")
            }
          >
            Copy
          </button>
        )}
        {send && (
          <>
            <button onClick={() => send(r.question, r.id)}>Regenerate</button>
            <button onClick={() => send(r.question, r.id, true)}>
              Edit question
            </button>
          </>
        )}
        {feedback && r.status !== "Evidence access changed" && (
          <>
            {["Helpful", "Not helpful"].map((k) => (
              <button
                key={k}
                aria-pressed={r.feedback?.category === k}
                onClick={() => vote(k)}
              >
                {k}
              </button>
            ))}
            <button onClick={() => open("report")}>Report</button>
          </>
        )}
      </div>
      {panel === "report" ? (
        <Feedback r={r} close={close} />
      ) : (
        panel && (
          <Inspector
            id={r.id}
            refId={panel === "overview" ? "" : panel}
            close={close}
          />
        )
      )}
    </article>
  );
}

function History() {
  const [params] = useSearchParams(),
    [page, set] = useState(1),
    [mode, change] = useState("");
  const q = usePrivate(
    "/ai/responses?page=" + page + "&" + params + (mode ? "&mode=" + mode : ""),
    12000,
  );
  return (
    <>
      <Head
        title="Response History"
        sub="Review your attempts, revisions and their evidence."
      >
        <Link to="/ai-workspace">New chat</Link>
      </Head>
      <section className="card stack">
        <select
          aria-label="Filter retrieval"
          value={mode}
          onChange={(e) => {
            set(1);
            change(e.target.value);
          }}
        >
          <option value="">All retrieval modes</option>
          {modes.map((k) => (
            <option key={k}>{k}</option>
          ))}
        </select>
        {q.isError || !q.data ? (
          <Busy query={q} />
        ) : (
          <>
            {!q.data.total && <p>No matching responses yet.</p>}
            {q.data.items.map((r) => (
              <div key={r.id}>
                <Link to={"/ai-workspace?chat=" + r.chat}>
                  Open conversation
                </Link>
                <Answer r={r} />
              </div>
            ))}
            <Pages page={page} set={set} more={q.data.total > page * 15} />
          </>
        )}
      </section>
    </>
  );
}
function Pages({ page, set, more }) {
  return (
    <div className="tools">
      {page > 1 && <button onClick={() => set(page - 1)}>Previous</button>}
      {more && <button onClick={() => set(page + 1)}>Next</button>}
    </div>
  );
}
function List({ current = "", close = () => {} }) {
  const [page, set] = useState(1),
    [q, search] = useState("");
  const data = usePrivate(
    "/chat/sessions?page=" + page + "&q=" + encodeURIComponent(q),
  );
  const groups = [
    "Pinned",
    "Today",
    "Yesterday",
    "Previous seven days",
    "Older",
    "Archived",
  ];
  function group(x) {
    const diff = Math.floor(
      (new Date().setHours(0, 0, 0, 0) -
        new Date(x.updated).setHours(0, 0, 0, 0)) /
        86400000,
    );
    return x.archived
      ? 5
      : x.pinned
        ? 0
        : diff < 1
          ? 1
          : diff === 1
            ? 2
            : diff <= 7
              ? 3
              : 4;
  }
  return (
    <div className="aiList stack">
      <Button asChild>
        <Link to="/ai-workspace" onClick={close}>
          <Plus />
          New chat
        </Link>
      </Button>
      <input
        placeholder="Search titles"
        aria-label="Search conversations"
        value={q}
        onChange={(e) => {
          search(e.target.value);
          set(1);
        }}
      />
      {data.isError || !data.data ? (
        <Busy query={data} />
      ) : (
        <>
          {!data.data.total && <small>No conversations found.</small>}
          {groups.map((label, i) => {
            const items = data.data.items.filter((x) => group(x) === i);
            return items.length ? (
              <div key={i}>
                <small>{label}</small>
                {items.map((x) => (
                  <Link
                    onClick={close}
                    key={x.id}
                    aria-current={x.id === current}
                    to={"/ai-workspace?chat=" + x.id}
                  >
                    <MessagesSquare />
                    {x.title}
                  </Link>
                ))}
              </div>
            ) : null;
          })}
          <Pages page={page} set={set} more={page * 40 < data.data.total} />
        </>
      )}
    </div>
  );
}
function Usage() {
  const [days, set] = useState(30),
    q = usePrivate("/dashboard/ai?days=" + days);
  if (!q.data) return <Busy query={q} />;
  const { status, modes, feedback, ...totals } = q.data;
  return (
    <>
      <Head
        title="AI Usage"
        sub="Your retained responses · measured averages in milliseconds"
      >
        <select
          aria-label="Time range"
          value={days}
          onChange={(e) => set(+e.target.value)}
        >
          {[7, 30, 90, 365].map((d) => (
            <option value={d} key={d}>
              {d} days
            </option>
          ))}
        </select>
      </Head>
      <div className="two">
        {Object.entries({
          Overview: totals,
          Outcomes: status,
          Retrieval: modes,
          Feedback: feedback,
        }).map(([k, v]: any) => (
          <section className="card stack" key={k}>
            <h2>{k}</h2>
            {Object.keys(v).length ? (
              <Facts data={v} />
            ) : (
              <p>No activity in this period.</p>
            )}
          </section>
        ))}
      </div>
    </>
  );
}
function Workspace({ options: o }) {
  const [params] = useSearchParams(),
    go = useNavigate(),
    id = params.get("chat") || "",
    path = "/chat/sessions/" + id,
    p = o.preferences;
  const health = usePrivate("/health/rag", 15000),
    chat = usePrivate(id ? path : "", 10000);
  const [mode, setMode] = useState(p.mode || o.mode),
    [show, toggle] = useState(p.history_panel),
    [panel, open] = useState(""),
    [text, type] = useState(""),
    [previous, revise] = useState(""),
    [stage, setStage] = useState(""),
    [term, search] = useState("");
  const [scope, setScope] = useState<any>({
    type: "all",
    document_ids: [],
    source_ids: [],
  });
  const area = useRef<HTMLTextAreaElement>(null),
    bottom = useRef<HTMLDivElement>(null),
    active = useRef<any>(null);
  const data = chat.data,
    close = () => open(""),
    messages = data?.messages || [],
    busy = !!stage;
  useEffect(() => {
    const d = params.get("document"),
      s = params.get("source");
    setScope({
      type: d ? "documents" : s ? "sources" : "all",
      document_ids: d ? [d] : [],
      source_ids: s ? [s] : [],
    });
    type("");
    revise("");
    close();
    return () => {
      if (active.current) {
        active.current.left = true;
        active.current.controller.abort();
      }
    };
  }, [params.toString()]);
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "nearest" });
  }, [messages.length, stage]);
  const chosen = data?.scope || scope,
    kind = chosen.type,
    ids = kind === "documents" ? chosen.document_ids : chosen.source_ids;
  const selected =
      data?.selected_scope ?? (o[kind] || []).filter((x) => ids.includes(x.id)),
    invalid =
      data?.scope_available === false ||
      (kind !== "all" && (!ids.length || selected.length !== ids.length));
  const ready =
    health.data?.ready &&
    ((data?.mode || mode) === "keyword" || health.data.embedding);
  function patch(body) {
    run(() => api.patch(path, body), "Conversation updated", close);
  }
  async function stop() {
    const job = active.current;
    if (!job) return;
    job.controller.abort();
    if (job.id)
      try {
        await api.post("/ai/generations/" + job.id + "/cancel");
      } catch {
        toast.error("Check the response status.");
      }
  }
  async function send(question = text, parent = previous, edit = false) {
    if (edit) {
      type(question);
      revise(parent);
      area.current?.focus();
      return;
    }
    if (active.current || !question.trim() || invalid || !ready) return;
    const job: any = { controller: new AbortController() };
    active.current = job;
    setStage("Starting");
    let key = id;
    try {
      if (!key)
        key = (
          await api.post("/chat/sessions", { scope, mode, ...selection() })
        ).data.id;
      const res = await fetch("/api/v1/chat/sessions/" + key + "/stream", {
        method: "POST",
        credentials: "include",
        headers: { "X-Sieve": "1", "Content-Type": "application/json" },
        body: JSON.stringify({
          message: question,
          request_id: crypto.randomUUID(),
          previous: parent || null,
        }),
        signal: job.controller.signal,
      });
      if (!res.ok) throw Error((await res.json()).detail);
      type("");
      revise("");
      const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += value;
        const lines = buffer.split("\n");
        buffer = lines.pop()!;
        for (const line of lines.filter(Boolean)) {
          const item = JSON.parse(line);
          job.id = item.id;
          setStage(
            item.stage + (item.chunks ? " · " + item.chunks + " chunks" : ""),
          );
        }
      }
    } catch (e: any) {
      if (e.name !== "AbortError") toast.error(error(e));
    } finally {
      active.current = null;
      setStage("");
      if (
        !id &&
        !job.left &&
        key &&
        location.pathname === "/ai-workspace" &&
        !location.search.includes("chat=")
      )
        go("/ai-workspace?chat=" + key, { replace: true });
      await client.invalidateQueries();
    }
  }
  const [aside, setAside] = useState(true);
  if (id && (!data || chat.isError)) return <Busy query={chat} />;
  const latest = messages.at(-1);

  const list = <List current={id} close={close} />;
  const label =
    kind === "all"
      ? "All approved knowledge"
      : selected
          .map((x) => x.title + (x.number ? " · v" + x.number : ""))
          .join(", ") || "Select " + kind;
  return (
    <div className="aiShell">
      {show && <div className="aiSide">{list}</div>}
      <section className="aiMain">
        <div className="aiTop">
          <button
            aria-label="Toggle conversations"
            onClick={() =>
              matchMedia("(max-width: 1050px)").matches
                ? open("list")
                : toggle(!show)
            }
          >
            <PanelLeft />
          </button>
          <div className="grow min-w-0">
            <h2>{data?.title || "AI Assistant"}</h2>
            <small>
              {health.isPending
                ? "Checking model"
                : ready
                  ? "● " + health.data.model
                  : "Model or retrieval unavailable"}{" "}
              · Knowledge Grounded
            </small>
          </div>
          <button
            aria-label="New chat"
            disabled={busy}
            onClick={() => {
              go("/ai-workspace");
              type("");
              revise("");
            }}
          >
            <Plus />
          </button>
          <button
            aria-label="Conversation settings"
            disabled={busy}
            onClick={() => open("settings")}
          >
            <SlidersHorizontal />
          </button>
        </div>
        <div className="aiBody">
          {!messages.length && !busy && (
            <div className="aiWelcome">
              <div className="aiGlyph">
                <BookOpen />
              </div>
              <h1>Ask your knowledge.</h1>
              <p>
                Get answers grounded in your approved documents and trace every
                response back to its sources.
              </p>
              {o.documents.length ? (
                <div className="aiSuggestions">
                  {[
                    "Summarize the selected document",
                    "Compare the selected documents",
                    "Find a policy about ",
                    "Explain the term ",
                  ].map((x, i) => (
                    <button
                      key={x}
                      onClick={() => {
                        type(x);
                        if (i < 2 && !id) {
                          setScope({
                            type: "documents",
                            document_ids: [],
                            source_ids: [],
                          });
                          open("scope");
                        } else area.current?.focus();
                      }}
                    >
                      {x}
                      <ChevronRight />
                    </button>
                  ))}
                </div>
              ) : (
                <>
                  <h3>No eligible knowledge is available yet.</h3>
                  <div className="tools justify-center">
                    <Link to="/upload-document">Upload Document</Link>
                    <Link to="/documents">View Documents</Link>
                    <Link to="/memory-library">Memory Library</Link>
                    <Link to="/processing-queue">Processing Queue</Link>
                  </div>
                </>
              )}
            </div>
          )}
          {messages.map((r) => (
            <Answer
              key={r.id}
              r={r}
              p={p}
              send={busy || data.archived ? null : send}
              feedback={o.feedback}
            />
          ))}
          {busy && (
            <div role="status" className="aiProgress">
              {stage}…
            </div>
          )}
          <div ref={bottom} />
        </div>
        <div className="aiComposer">
          {invalid && (
            <p>
              Scope unavailable.{" "}
              {id
                ? "Start a new chat."
                : "Choose eligible documents or sources."}
            </p>
          )}
          {!ready && !health.isPending && (
            <p>
              Check the local Ollama service, configured model and embedding
              cache.
            </p>
          )}
          {previous && (
            <button onClick={() => revise("")}>
              Revising #{previous.slice(0, 8)} ×
            </button>
          )}
          {data?.archived ? (
            <Button onClick={() => patch({ archived: false })}>
              Restore conversation
            </Button>
          ) : (
            <>
              <textarea
                ref={area}
                rows={2}
                aria-label="Ask a question"
                placeholder="Ask a question about your knowledge…"
                value={text}
                disabled={busy}
                maxLength={o.limit}
                onChange={(e) => type(e.target.value)}
                onKeyDown={(e) => {
                  if (
                    p.enter_to_send &&
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault();
                    send();
                  }
                }}
              />
              <PurposePicker chat={data} />
              <div className="tools">
                <button
                  className="aiScope"
                  title={label}
                  disabled={busy}
                  onClick={() => open("scope")}
                >
                  {label}
                </button>
                <select
                  aria-label="Retrieval mode"
                  disabled={busy}
                  value={data?.mode || mode}
                  onChange={(e) =>
                    id
                      ? patch({ mode: e.target.value })
                      : setMode(e.target.value)
                  }
                >
                  {modes.map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
                <small className="ml-auto">
                  {text.length}/{o.limit}
                </small>
                {busy ? (
                  <Button onClick={stop} aria-label="Stop generation">
                    <Square /> Stop
                  </Button>
                ) : (
                  <Button
                    aria-label="Send"
                    disabled={
                      !text.trim() ||
                      invalid ||
                      !ready ||
                      (!id && !o.documents.length)
                    }
                    onClick={() => send()}
                  >
                    <ArrowUp />
                  </Button>
                )}
              </div>
            </>
          )}
        </div>
      </section>
      {latest && (
        <div className={"aiRail " + (aside ? "" : "aiHidden")}>
          <button onClick={() => setAside(!aside)} aria-label="Toggle evidence">
            <BookOpen /> {aside && "Evidence"}
          </button>
          {aside && (
            <div className="stack">
              <small>Latest response</small>
              <h3>{latest.status}</h3>
              <Facts
                data={{
                  retrieved: latest.evidence.length,
                  provided: latest.evidence.filter((x) => x.provided).length,
                  cited: latest.evidence.filter((x) => x.cited).length,
                  total_ms: latest.metrics.total_ms,
                }}
              />
              {latest.evidence.map((x) => (
                <details key={x.id}>
                  <summary>
                    {x.ref} {x.title} · v{x.number}
                  </summary>
                  <small>
                    {x.cited
                      ? "Cited"
                      : x.provided
                        ? "Provided to model"
                        : x.excluded}{" "}
                    · {x.source_name}
                  </small>
                  <p>{x.body}</p>
                  <Link to={"/memories/" + x.id}>View memory</Link>
                </details>
              ))}
            </div>
          )}
        </div>
      )}
      {panel === "list" && (
        <Modal title="Conversations" close={close}>
          {list}
        </Modal>
      )}
      {panel === "scope" && (
        <Modal title="Knowledge scope" close={close}>
          <div className="stack">
            {id ? (
              <>
                <p>{label}</p>
                <Link to="/ai-workspace">
                  Select a different scope in a new chat
                </Link>
              </>
            ) : (
              <>
                <select
                  aria-label="Scope"
                  value={kind}
                  onChange={(e) =>
                    setScope({
                      type: e.target.value,
                      document_ids: [],
                      source_ids: [],
                    })
                  }
                >
                  <option value="all">All approved knowledge</option>
                  <option value="documents">Documents</option>
                  <option value="sources">Knowledge sources</option>
                </select>
                {kind !== "all" && (
                  <>
                    <input
                      placeholder="Search eligible knowledge"
                      value={term}
                      onChange={(e) => search(e.target.value)}
                    />
                    <small>{ids.length} selected</small>
                    {o[kind]
                      .filter((x) =>
                        x.title.toLowerCase().includes(term.toLowerCase()),
                      )
                      .map((x) => (
                        <label key={x.id}>
                          <input
                            type="checkbox"
                            checked={ids.includes(x.id)}
                            onChange={(e) =>
                              setScope({
                                ...scope,
                                [kind === "documents"
                                  ? "document_ids"
                                  : "source_ids"]: e.target.checked
                                  ? [...ids, x.id]
                                  : ids.filter((k) => k !== x.id),
                              })
                            }
                          />{" "}
                          {x.title} {x.number && "· v" + x.number}
                        </label>
                      ))}
                  </>
                )}
                <Button disabled={invalid} onClick={close}>
                  Apply scope
                </Button>
              </>
            )}
          </div>
        </Modal>
      )}
      {panel === "settings" && (
        <Modal title="Conversation settings" close={close}>
          <div className="stack">
            <Link to="/ai-preferences">AI preferences & privacy</Link>
            {data && (
              <>
                <form
                  className="stack"
                  onSubmit={(e) => {
                    e.preventDefault();
                    patch({
                      title: new FormData(e.currentTarget).get("title"),
                    });
                  }}
                >
                  <input
                    name="title"
                    aria-label="Title"
                    required
                    maxLength={120}
                    defaultValue={data.title}
                  />
                  <Button>Rename</Button>
                </form>
                <Button
                  variant="outline"
                  onClick={() => patch({ pinned: !data.pinned })}
                >
                  {data.pinned ? "Unpin" : "Pin"}
                </Button>
                <Button
                  variant="outline"
                  onClick={() => patch({ archived: !data.archived })}
                >
                  {data.archived ? "Restore" : "Archive"}
                </Button>
                {p.allow_export && (
                  <Button
                    variant="outline"
                    onClick={() =>
                      run(async () => {
                        const a = document.createElement("a");
                        a.href = URL.createObjectURL(
                          (
                            await api.get(path + "/export", {
                              responseType: "blob",
                            })
                          ).data,
                        );
                        a.download = "conversation.json";
                        a.click();
                        URL.revokeObjectURL(a.href);
                      }, "Exported")
                    }
                  >
                    Export JSON
                  </Button>
                )}
                <Button variant="destructive" onClick={() => open("delete")}>
                  Delete conversation
                </Button>
              </>
            )}
          </div>
        </Modal>
      )}
      {panel === "delete" && (
        <Confirm
          title="Delete conversation?"
          detail="Permanently delete all messages, references and feedback."
          close={close}
          action={async () => {
            await api.delete(path);
            go("/ai-workspace", { replace: true });
          }}
        />
      )}
    </div>
  );
}
function Assistant() {
  const q = usePrivate("/chat/options", 20000);
  return q.data && !q.isError ? (
    <Workspace options={q.data} />
  ) : (
    <Busy query={q} />
  );
}
export default function AI() {
  const path = useLocation().pathname;
  if (path === "/conversations")
    return (
      <>
        <Head title="Conversations" />
        <section className="card">
          <List />
        </section>
      </>
    );
  if (path === "/response-history") return <History />;
  if (path === "/ai-usage") return <Usage />;
  if (path === "/ai-workspace") return <Assistant />;
  return <Settings admin={path === "/language-models"} />;
}
