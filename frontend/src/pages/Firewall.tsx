import { useState, useEffect, useRef } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  ShieldCheck,
  Plus,
  Activity,
  Scale,
  Clock,
  LockKeyhole,
} from "lucide-react";
import {
  Bar,
  BarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  api,
  client,
  run,
  useData,
  Head,
  Busy,
  Empty,
  Modal,
  Button,
  Badge,
  date,
  error,
  toast,
} from "../shared";
import "../firewall.css";

const root = "/firewall/",
  base = "/memory-firewall/";
const words = (s: string) =>
  s.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
const timestamp = (s) => (s ? date(s, true) : "—");
const identifier = (s) => String(s || "").slice(0, 8);
const label = (v) => (typeof v === "string" ? v : v.name || v.title || v.id);
function Options({ items }) {
  return (
    <>
      {items.map((x) => (
        <option key={x.id || x} value={x.id || x}>
          {label(x)}
        </option>
      ))}
    </>
  );
}
let choice = { purpose: null as string | null, justification: "" };
export function selection() {
  return { ...choice };
}
api.interceptors.request.use((c) => {
  if (c.url?.startsWith("/auth/logout") || c.url?.startsWith("/auth/login"))
    choice = { purpose: null, justification: "" };
  if (
    choice.purpose &&
    /^\/(dependencies|memories|memory-|documents|search|retrieval-logs|chat\/options|firewall\/resources|dashboard\/memory)/.test(
      c.url || "",
    )
  ) {
    c.headers.set("X-Purpose", choice.purpose);
    c.headers.set("X-Justification", encodeURIComponent(choice.justification));
  }
  return c;
});
export function PurposePicker({ chat = null as any, onChange = () => {} }) {
  const q = useData(root + "purposes/available", true, 15000);
  const [pid, set] = useState(choice.purpose || ""),
    [reason, write] = useState(choice.justification);
  const state = useData(root + "context", true, 15000);
  const previous = useRef(state.data);
  useEffect(() => {
    if (!state.data) return;
    const changed =
      previous.current &&
      JSON.stringify(previous.current) !== JSON.stringify(state.data);
    previous.current = state.data;
    if (changed) {
      onChange();
      client.resetQueries({
        predicate: (q) =>
          /^\/(dependencies|memories|memory-|retrieval-logs|search|chat\/|ai\/responses|firewall\/resources|dashboard\/memory)/.test(
            String(q.queryKey[0]),
          ),
      });
    }
  }, [state.data]);
  if (!q.data)
    return (
      <small>
        {q.isError ? "Purpose list unavailable" : "Checking purposes…"}
      </small>
    );
  const current = chat ? chat.purpose : pid;
  const item = q.data.find((x) => x.id === current);
  const apply = (purpose, justification) => {
    choice = { purpose: purpose || null, justification };
    onChange();
    client.resetQueries({
      predicate: (q) =>
        /^\/(dependencies|memories|memory-|retrieval-logs|search|chat\/options|documents|firewall\/resources|dashboard\/memory)/.test(
          String(q.queryKey[0]),
        ),
    });
  };
  return (
    <div className="fw-picker tools">
      <ShieldCheck />
      <small>{state.data?.mode}</small>
      {chat ? (
        <small>
          Purpose · {item?.name || (current ? "Unavailable" : "Unset")}{" "}
          {chat.purpose_until && " · Until " + timestamp(chat.purpose_until)} ·
          Start a new chat to change
        </small>
      ) : (
        <>
          <select
            aria-label="Purpose"
            value={pid}
            onChange={(e) => {
              set(e.target.value);
              write("");
              apply(e.target.value, "");
            }}
          >
            <option value="">Purpose · Unset</option>
            <Options items={q.data} />
            {pid && !item && (
              <option value={pid} disabled>
                Purpose unavailable
              </option>
            )}
          </select>
          {item && (
            <small>
              {item.hours}h chat limit {item.approval && " · Approval required"}
            </small>
          )}
          {item && (
            <>
              <input
                aria-label="Purpose justification"
                placeholder={
                  item.justification
                    ? "Justification required"
                    : "Optional justification"
                }
                value={reason}
                maxLength={500}
                onChange={(e) => write(e.target.value)}
              />
              <Button
                type="button"
                variant="outline"
                onClick={() => apply(pid, reason)}
              >
                Apply reason
              </Button>
            </>
          )}
        </>
      )}
    </div>
  );
}
export function DocumentAccess({ version }) {
  const q = useData(root + "resources/" + version, true, 30000),
    g = useData(root + "access-requests");
  if (!q.data) return <Busy query={q} />;
  const d = q.data;
  if (!d) return <p>Open the current version to review AI access.</p>;
  return (
    <section className="card stack">
      <h2>AI access · {d.level}</h2>
      <p>
        Review · {d.review} / Scan · {d.scan}
      </p>
      <PurposePicker />
      <Link to={base + "requests?version=" + version}>Request access</Link>
      <Facts
        data={{
          grants: g.data
            ?.filter((x) => x.version === version && x.grant)
            .map((x) => x.grant),
          ...d,
        }}
      />
    </section>
  );
}
function Facts({ data }) {
  return (
    <dl className="fw-facts">
      {Object.entries(data || {})
        .filter(([, v]) => v !== undefined)
        .map(([k, v]: any) => (
          <div key={k}>
            <dt>{words(k)}</dt>
            <dd>
              {Array.isArray(v) ? (
                v.length ? (
                  v.map((x, i) => (
                    <div key={i}>
                      {typeof x === "object" ? <Facts data={x} /> : String(x)}
                    </div>
                  ))
                ) : (
                  "None"
                )
              ) : typeof v === "object" && v ? (
                <Facts data={v} />
              ) : typeof v === "boolean" ? (
                v ? (
                  "Yes"
                ) : (
                  "No"
                )
              ) : (
                (v ?? "—")
              )}
            </dd>
          </div>
        ))}
    </dl>
  );
}
function Grid({ items, columns, render, remote = null as any }) {
  const [search, set] = useState(""),
    [p, turn] = useState(1),
    [asc, toggle] = useState(false);
  const rows = items.filter((x) =>
    JSON.stringify(x).toLowerCase().includes(search.toLowerCase()),
  );
  if (asc) rows.reverse();
  const total = remote?.total ?? rows.length,
    n = remote?.p ?? p,
    move = remote?.move ?? turn;
  const visible = remote ? rows : rows.slice((p - 1) * 10, p * 10);
  return (
    <section className="card stack">
      {!remote && (
        <div className="tools">
          <input
            aria-label="Search records"
            placeholder="Search records"
            value={search}
            onChange={(e) => {
              set(e.target.value);
              turn(1);
            }}
          />
          <Button variant="outline" onClick={() => toggle(!asc)}>
            Reverse order
          </Button>
        </div>
      )}
      {visible.length ? (
        <div className="fw-scroll">
          <table>
            <thead>
              <tr>
                {columns.map((k) => (
                  <th key={k}>{k}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visible.map((x) => (
                <tr key={x.id}>
                  {render(x).map((cell, i) => (
                    <td key={i}>{cell}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty>No matching records</Empty>
      )}
      <div className="between">
        <small>
          {total} records · Page {n} of {Math.max(1, Math.ceil(total / 10))}
        </small>
        <div className="tools">
          <Button
            variant="outline"
            disabled={n <= 1}
            onClick={() => move(n - 1)}
          >
            Previous
          </Button>
          <Button
            variant="outline"
            disabled={n * 10 >= total}
            onClick={() => move(n + 1)}
          >
            Next
          </Button>
        </div>
      </div>
    </section>
  );
}
function Chart({ data, title }) {
  const rows = Object.entries(data).map(([name, count]) => ({ name, count }));
  return (
    <section className="card stack">
      <h2>{title}</h2>
      {rows.length ? (
        <ResponsiveContainer width="100%" height={174}>
          <BarChart data={rows}>
            <XAxis
              dataKey="name"
              tick={{ fontSize: 10 }}
              tickFormatter={(x) => x.slice(0, 13)}
            />
            <YAxis width={36} allowDecimals={false} />
            <Tooltip
              contentStyle={{
                background: "var(--paper)",
                borderColor: "var(--border)",
              }}
            />
            <Bar
              isAnimationActive={false}
              maxBarSize={72}
              dataKey="count"
              radius={[4, 4, 0, 0]}
              fill="var(--accent)"
            />
          </BarChart>
        </ResponsiveContainer>
      ) : (
        <Empty>No activity recorded</Empty>
      )}
    </section>
  );
}
function Overview({ o, admin }) {
  const h = o.health;
  const values = [
    [
      "Decisions",
      Object.values(o.enforced).reduce((x: number, y: any) => x + y, 0),
      Activity,
    ],
    ["Allowed", o.enforced.ALLOW, ShieldCheck],
    ["Denied", o.enforced.DENY, LockKeyhole],
    ["Review required", o.enforced.REVIEW_REQUIRED, Scale],
    ...(admin
      ? [
          ["Active policies", h.active_policies, ShieldCheck],
          ["Active grants", h.active_grants, Clock],
          ["Pending requests", h.pending_requests, Scale],
          ["Restricted resources", h.restricted, LockKeyhole],
        ]
      : []),
  ];
  return (
    <>
      <div className="fw-metrics">
        {values.map(([title, count, Icon]: any) => (
          <section key={title} className="card">
            <div className="between">
              <p>{title}</p>
              <Icon />
            </div>
            <strong>{count ?? 0}</strong>
          </section>
        ))}
      </div>
      <div className="fw-pair">
        {Object.entries({
          "Decisions by day": o.timeline,
          "Enforced outcomes": o.enforced,
          "Policy evaluation": o.evaluated,
          "Primary reasons": o.reasons,
          Operations: o.operations_count,
          ...(admin ? { Classification: o.classifications } : {}),
          "Purpose identifiers": o.purposes,
        }).map(([title, data]) => (
          <Chart key={title} title={title} data={data} />
        ))}
      </div>
    </>
  );
}
function Decisions({ o }) {
  const [filters, set] = useState<any>({}),
    [p, move] = useState(1),
    [detail, show] = useState<any>();
  const params = new URLSearchParams({ p: String(p) });
  for (const [k, v] of Object.entries(filters))
    if (v)
      params.set(
        k,
        ["start", "end"].includes(k)
          ? new Date(String(v)).toISOString()
          : String(v),
      );
  const q = useData(root + "decisions?" + params);
  const change = (k, v) => {
    set({ ...filters, [k]: v });
    move(1);
  };
  const outcomes = ["ALLOW", "DENY", "REVIEW_REQUIRED", "INDETERMINATE"];
  return (
    <>
      <div className="fw-fields card">
        {Object.entries({
          q: null,
          operation: o.operations,
          evaluated: outcomes,
          enforced: outcomes,
          mode: ["Monitor", "Enforce"],
          start: null,
          end: null,
          purpose: null,
          ...(o.admin ? { level: o.levels, subject: null, rule: null } : {}),
        }).map(([k, items]) => (
          <label key={k}>
            {k === "q" ? "Search decisions" : words(k)}
            {items ? (
              <select onChange={(e) => change(k, e.target.value)}>
                <option value="">All</option>
                <Options items={items} />
              </select>
            ) : (
              <input
                type={
                  ["start", "end"].includes(k) ? "datetime-local" : "search"
                }
                placeholder={k === "q" ? "Reference or operation" : "UUID"}
                onChange={(e) => change(k, e.target.value)}
              />
            )}
          </label>
        ))}
        <label>
          <input
            type="checkbox"
            onChange={(e) => change("oldest", e.target.checked)}
          />{" "}
          Oldest first
        </label>
      </div>
      {!q.data ? (
        <Busy query={q} />
      ) : (
        <Grid
          items={q.data.items}
          remote={{ p, move, total: q.data.total }}
          columns={[
            "Reference",
            "Operation",
            "Purpose",
            "Evaluated",
            "Enforced",
            "Mode",
            "Reason",
          ]}
          render={(x) => [
            <button className="link" onClick={() => show(x)}>
              {identifier(x.id)}
              <small>{timestamp(x.created)}</small>
            </button>,
            x.operation,
            identifier(x.purpose) || "Unset",
            <Badge>{x.evaluated}</Badge>,
            <Badge>{x.enforced}</Badge>,
            x.mode,
            x.reasons?.join(", ") || x.explanation,
          ]}
        />
      )}
      {detail && (
        <Modal title="Authorization decision" close={() => show(null)}>
          {detail.trace && (
            <ol className="fw-steps">
              {Object.entries(detail.trace).map(([k, v]) => (
                <li key={k}>
                  <ShieldCheck />
                  {words(k)} · {String(v)}
                </li>
              ))}
              <li>
                <Scale />
                Enforced · {detail.enforced}
              </li>
            </ol>
          )}
          <Facts data={{ ...detail, trace: undefined }} />
        </Modal>
      )}
    </>
  );
}
const presets = {
  "Verified sources": { verified: true },
  "Current security inspection": { scan: true },
  "Unresolved critical findings": { severity: "Critical" },
  "Confidential knowledge": { levels: ["Confidential"] },
  "Restricted review": {
    levels: ["Restricted"],
    effect: "REVIEW_REQUIRED",
    grantable: true,
  },
  "General assistance": { levels: ["Internal", "Public"] },
  "Unclassified knowledge": { levels: ["Unclassified"], effect: "DENY" },
  "Evidence visibility": {
    operations: ["CITATION_VIEW", "EVIDENCE_VIEW", "CHAT_HISTORY_VIEW"],
  },
  Maintenance: {
    operations: [
      "MEMORY_CREATE",
      "MEMORY_REGENERATE",
      "EMBEDDING_CREATE",
      "EMBEDDING_PUBLISH",
    ],
  },
};
function inputForm(state, set) {
  return (key, title, options: any = null, type = "text", required = false) => {
    let v = state[key];
    const update = (v) => set({ ...state, [key]: v });
    if (type === "check")
      return (
        <label key={key}>
          <input
            type="checkbox"
            checked={!!v}
            onChange={(e) => update(e.target.checked)}
          />{" "}
          {title}
        </label>
      );
    if (type === "many")
      return (
        <fieldset key={key} className="fw-many">
          <legend>{title}</legend>
          {options.map((x) => {
            const id = x.id || x;
            return (
              <label key={id}>
                <input
                  type="checkbox"
                  checked={v?.includes(id) || false}
                  onChange={(e) =>
                    update(
                      e.target.checked
                        ? [...(v || []), id]
                        : v.filter((i) => i !== id),
                    )
                  }
                />{" "}
                {label(x)}
              </label>
            );
          })}
        </fieldset>
      );
    return (
      <label key={key}>
        {title}
        {options ? (
          <select
            aria-label={title}
            required={required}
            value={v ?? ""}
            onChange={(e) => update(e.target.value || null)}
          >
            <option value="">{required ? "Select…" : "Any"}</option>
            <Options items={options} />
          </select>
        ) : (
          <input
            required={required}
            value={
              type === "datetime-local" && v
                ? new Date(
                    new Date(v).getTime() -
                      new Date(v).getTimezoneOffset() * 60000,
                  )
                    .toISOString()
                    .slice(0, 16)
                : (v ?? "")
            }
            type={type}
            onChange={(e) =>
              update(
                type === "datetime-local"
                  ? e.target.value
                    ? new Date(e.target.value).toISOString()
                    : null
                  : type === "number"
                    ? Number(e.target.value)
                    : e.target.value,
              )
            }
          />
        )}
      </label>
    );
  };
}

function Builder({ o, c, docs, purposes, initial, submit, close }) {
  const [code, setCode] = useState(initial?.code || ""),
    [r, set] = useState<any>(
      initial?.definition || {
        name: "",
        priority: 50,
        effect: "DENY",
        operations: [],
      },
    ),
    [impact, preview] = useState<any>();
  const field = inputForm(r, (v) => {
    set(v);
    preview(null);
  });
  return (
    <form
      className="stack"
      onSubmit={async (e) => {
        e.preventDefault();
        try {
          if (!impact) {
            preview((await api.post(root + "validate-policy", r)).data);
            return;
          }
          submit("policies", { code, definition: r }, "Save draft", close);
        } catch (e) {
          toast.error(error(e));
        }
      }}
    >
      <section className="card stack">
        <div className="between">
          <h2>1. Policy details</h2>
          <Button type="button" variant="outline" onClick={close}>
            Close builder
          </Button>
        </div>
        <div className="fw-fields">
          <label>
            Starter template
            <select
              defaultValue=""
              onChange={(e) => {
                const name = e.target.value;
                if (name) {
                  set({
                    name,
                    priority: 50,
                    effect: "ALLOW",
                    operations: o.operations.slice(4),
                    ...presets[name],
                  });
                  preview(null);
                }
              }}
            >
              <option value="">Custom policy</option>
              <Options items={Object.keys(presets)} />
            </select>
          </label>
          <label>
            Policy code
            <input
              required
              disabled={!!initial?.code}
              value={code}
              pattern="[a-z][a-z0-9_\-]{1,47}"
              onChange={(e) => setCode(e.target.value)}
            />
          </label>
          {field("name", "Policy name", null, "text", true)}
          {field("description", "Description")}
          {field("priority", "Priority", null, "number", true)}
          {field("starts", "Starts", null, "datetime-local")}
          {field("expires", "Expires", null, "datetime-local")}
        </div>
      </section>
      <section className="card stack">
        <h2>2. Who</h2>
        <div className="fw-fields">
          {field("role", "Role", ["Admin", "User"])}
          {field("subject", "User", c.users)}
          {field("owner_only", "Owner only", null, "check")}
        </div>
      </section>
      <section className="card stack">
        <h2>3. Resources</h2>
        <div className="fw-fields">
          {field("document", "Document", docs)}
          {field("version", "Version", versions(docs))}
          {field("source", "Source", c.sources)}
          {field("category", "Category")}
          {field("kind", "Memory type", [
            "Knowledge Segment",
            "Reference Memory",
            "Document Memory",
          ])}
        </div>
        {field(
          "levels",
          "Classifications · empty matches any",
          o.levels,
          "many",
        )}
      </section>
      <section className="card stack">
        <h2>4. Purpose</h2>
        {field(
          "purposes",
          "Authorized purposes · empty matches any",
          purposes.items.filter((x) => x.enabled),
          "many",
        )}
        {field("except_purposes", "Exclude selected purposes", null, "check")}
        {field("justification", "Require justification", null, "check")}
      </section>
      <section className="card stack">
        <h2>5. Security requirements</h2>
        <p>
          Ownership, current versions, integrity, approval and mandatory scanner
          checks always apply to retrieval.
        </p>
        <div className="fw-fields">
          {field("verified", "Verified source", null, "check")}
          {field("scan", "Current completed scan", null, "check")}
          {field("classified", "Require classification", null, "check")}
          {field("severity", "Block unresolved findings at or above", [
            "Low",
            "Medium",
            "High",
            "Critical",
          ])}
        </div>
      </section>
      <section className="card stack">
        <h2>6. Decision</h2>
        {field("operations", "Protected operations", o.operations, "many")}
        {field(
          "effect",
          "Effect",
          ["ALLOW", "DENY", "REVIEW_REQUIRED"],
          "text",
          true,
        )}
        {field(
          "grantable",
          "Allow a temporary grant for this review",
          null,
          "check",
        )}
      </section>
      <section className="card stack">
        <h2>7. Preview</h2>
        <p>
          {r.effect} · {r.operations.join(", ")} · Priority {r.priority}
        </p>
        {impact && <Facts data={impact} />}
        <Button>{impact ? "Save draft" : "Validate and preview"}</Button>
      </section>
    </form>
  );
}
const versions = (docs) =>
  docs.map((d) => ({ id: d.version, name: d.title + " · v" + d.number }));
function Management({ tab, o, c, docs, purposes, policies, requests }) {
  const [edit, open] = useState<any>(
      tab === "policies" && location.search === "?new=1" ? {} : null,
    ),
    [details, show] = useState<any>(),
    [data, set] = useState<any>({
      version: new URLSearchParams(location.search).get("version") || null,
      hours: 1,
    }),
    [answer, result] = useState<any>(),
    [selected, pick] = useState<string[]>([]);
  const field = inputForm(data, (v) => {
    set(v);
    result(null);
  });
  const people = c.users || [];
  const person = (id) =>
    people.find((x) => x.id === id)?.name || identifier(id);
  const purpose = (id) =>
    [...(purposes.items || []), ...o.available].find((x) => x.id === id)
      ?.name || identifier(id);
  const doc = (id) =>
    docs.find((x) => x.version === id)?.title || identifier(id);
  const submit = (
    path,
    body: any = {},
    title = "Confirm change",
    after = () => {},
    method = "post",
  ) => {
    const reason = prompt(title + " · Enter a reason (at least 5 characters).");
    if (!reason) return;
    if (reason.trim().length < 5) {
      toast.error("Enter at least 5 characters");
      return;
    }
    const basic = /^(grants|access-requests)\//.test(path);
    run(
      () =>
        api.request({
          method,
          url: root + path,
          data: {
            ...body,
            reason,
            ...(basic ? {} : { confirm: true, revision: tab==="settings" ? c.revision : o.revision }),
          },
        }),
      title + " saved",
      after,
    );
  };
  const action = (title, fn) => (
    <Button type="button" variant="outline" onClick={fn}>
      {title}
    </Button>
  );
  const view = (x) => action("Details", () => show(x));
  const assignments = purposes.assignments || [];
  const revs = policies.flatMap((x) =>
    x.versions.map((r) => ({
      ...r,
      code: x.code,
      name: x.code + " · v" + r.number,
    })),
  );
  const defaultRequest = {
    purpose: null,
    version: null,
    operation: null,
    hours: 1,
    justification: "",
  };
  const simulation = tab === "simulator";
  const form = (title, children, save, button = "Save") => (
    <form
      className="card stack"
      onSubmit={(e) => {
        e.preventDefault();
        save();
      }}
    >
      <h2>{title}</h2>
      {children}
      <div className="tools">
        <Button>{button}</Button>
        {edit &&
          action("Cancel", () => {
            open(null);
            set({});
          })}
      </div>
    </form>
  );
  const close = () => {
    open(null);
    set({});
  };
  const active = (g) =>
    g.revoked
      ? "Revoked"
      : Date.parse(g.expires) <= Date.now()
        ? "Expired"
        : "Active";
  return (
    <>
      {details && (
        <Modal title="Record details" close={() => show(null)}>
          <Facts data={details} />
        </Modal>
      )}
      {tab === "policies" &&
        (edit ? (
          <Builder
            o={o}
            c={c}
            docs={docs}
            purposes={purposes}
            initial={edit}
            submit={submit}
            close={close}
          />
        ) : (
          <>
            <div className="tools">
              <Button onClick={() => open({})}>
                <Plus />
                Create policy
              </Button>
              <Link to={base + "simulator"}>Simulate decision</Link>
            </div>
            <Grid
              items={policies}
              columns={[
                "Policy",
                "Latest draft",
                "Published",
                "Status",
                "Actions",
              ]}
              render={(x) => {
                const v = x.versions[0],
                  r = v.definition;
                return [
                  <>
                    <b>{r.name}</b>
                    <small>
                      {x.code} · Priority {r.priority}
                    </small>
                  </>,
                  <>
                    v{v.number} · {r.effect}
                    <small>{r.operations.join(", ")}</small>
                  </>,
                  x.active ? "v" + x.active : "—",
                  <Badge>{x.status}</Badge>,
                  <div className="tools">
                    {view(x)}
                    {action("Duplicate", () => open({ definition: r }))}
                    {x.status !== "Archived" && (
                      <>
                        {action("Edit", () =>
                          open({ code: x.code, definition: r }),
                        )}
                        {action("Publish", async () => {
                          try {
                            const { data } = await api.post(
                              root + "validate-policy",
                              r,
                            );
                            if (
                              confirm(
                                "Publish v" +
                                  v.number +
                                  "? Potential versions affected · " +
                                  data.potential_versions +
                                  "\n" +
                                  data.conflicts
                                    .map(
                                      (x) =>
                                        x.name +
                                        " · " +
                                        x.prevails +
                                        " prevails",
                                    )
                                    .join("\n"),
                              )
                            )
                              submit(
                                "policies/" + v.id + "/publish",
                                {},
                                "Publish policy",
                              );
                          } catch (e) {
                            toast.error(error(e));
                          }
                        })}
                        {x.status === "Active" &&
                          action("Disable", () =>
                            submit("policies/" + v.id + "/disable"),
                          )}
                        {action("Archive", () =>
                          submit("policies/" + v.id + "/archive"),
                        )}
                        <details>
                          <summary>Version history</summary>
                          {x.versions.map((y) => (
                            <div key={y.id}>
                              v{y.number} · {timestamp(y.created)} {view(y)}{" "}
                              {action("Restore as draft", () =>
                                open({
                                  code: x.code,
                                  definition: y.definition,
                                }),
                              )}
                            </div>
                          ))}
                        </details>
                      </>
                    )}
                  </div>,
                ];
              }}
            />
          </>
        ))}
      {tab === "purposes" && (
        <>
          {edit === "assign" ? (
            form(
              "Assign purpose",
              <div className="fw-fields">
                {field("purpose", "Purpose", purposes.items, "text", true)}
                {field("subject", "User", people)}
                {field("role", "Or role", ["Admin", "User"])}
                {field("starts", "Starts", null, "datetime-local")}
                {field("expires", "Expires", null, "datetime-local")}
              </div>,
              () => {
                const { purpose, ...body } = data;
                submit(
                  "purposes/" + purpose + "/assign",
                  body,
                  "Assign purpose",
                  close,
                );
              },
              "Assign",
            )
          ) : edit ? (
            form(
              "Purpose details",
              <div className="fw-fields">
                {field("code", "Purpose code", null, "text", true)}
                {field("name", "Name", null, "text", true)}
                {field("description", "Description")}
                {field("hours", "Maximum chat hours", null, "number")}
                {field("enabled", "Enabled", null, "check")}
                {field("approval", "Approval required", null, "check")}
                {field(
                  "justification",
                  "Justification required",
                  null,
                  "check",
                )}
              </div>,
              () => submit("purposes", data, "Save purpose", close),
            )
          ) : (
            <Button
              onClick={() => {
                open("new");
                set({ enabled: true, hours: 12 });
              }}
            >
              Create purpose
            </Button>
          )}
          <Grid
            items={purposes.items}
            columns={["Purpose", "Code", "Status", "Conditions", "Actions"]}
            render={(x) => [
              <>
                {x.name}
                <small>{x.description}</small>
              </>,
              x.code,
              x.enabled ? "Enabled" : "Disabled",
              <>
                {x.hours}h {x.justification && " · Justification"}{" "}
                {x.approval && " · Approval"}
              </>,
              <div className="tools">
                {action("Edit", () => {
                  const { id, created, updated, ...body } = x;
                  open("edit");
                  set(body);
                })}
                {x.enabled &&
                  action("Assign", () => {
                    open("assign");
                    set({ purpose: x.id });
                  })}
              </div>,
            ]}
          />
          <h2>Assignment history</h2>
          <Grid
            items={assignments}
            columns={["Purpose", "Subject", "Start", "Expiration", "Actions"]}
            render={(x) => [
              purpose(x.purpose),
              x.role || person(x.subject),
              timestamp(x.starts || x.created),
              timestamp(x.expires),
              x.revoked
                ? "Revoked"
                : action("Revoke", () =>
                    submit("assignments/" + x.id + "/revoke"),
                  ),
            ]}
          />
        </>
      )}
      {tab === "classifications" && (
        <>
          {o.admin && (
            <div className="card tools">
              {field("level", "Classification", o.levels)}
              <Button
                disabled={!selected.length || !data.level}
                onClick={() => {
                  if (
                    confirm(
                      "Change classification for " +
                        selected.map(doc).join(", ") +
                        "?",
                    )
                  )
                    submit(
                      "classifications",
                      { level: data.level, versions: selected },
                      "Classify",
                      () => pick([]),
                    );
                }}
              >
                Classify selected ({selected.length})
              </Button>
            </div>
          )}
          <Grid
            items={docs}
            columns={[
              "Document",
              "Version",
              "Classification",
              "Review",
              "Scan",
              "Actions",
            ]}
            render={(d) => [
              <label>
                {o.admin && (
                  <input
                    aria-label={"Select " + d.title}
                    type="checkbox"
                    checked={selected.includes(d.version)}
                    onChange={(e) =>
                      pick(
                        e.target.checked
                          ? [...selected, d.version]
                          : selected.filter((x) => x !== d.version),
                      )
                    }
                  />
                )}{" "}
                <Link to={"/documents/" + d.id + "?tab=Firewall"}>
                  {d.title}
                </Link>
              </label>,
              d.number,
              <Badge>{d.level}</Badge>,
              d.review,
              d.scan,
              <div className="tools">
                {view(d)}
                <Link to={"/memory-dependencies/impact?root=version:"+d.version}>Analyze impact</Link>
                <Link to={base + "requests?version=" + d.version}>
                  Request access
                </Link>
              </div>,
            ]}
          />
        </>
      )}
      {(simulation || (tab === "requests" && o.requests)) && (
        <div className={simulation ? "fw-pair" : ""}>
          {form(
            simulation
              ? "Simulate · No access changes"
              : "Request temporary access",
            <>
              <div className="fw-fields">
                {simulation &&
                  field("subject", "Subject", people, "text", true)}
                {field(
                  "version",
                  "Document version",
                  versions(docs),
                  "text",
                  true,
                )}
                {field(
                  "operation",
                  "Operation",
                  simulation ? o.operations : o.operations.slice(4),
                  "text",
                  true,
                )}
                {field(
                  "purpose",
                  "Purpose",
                  simulation ? purposes.items : o.available,
                  "text",
                  !simulation,
                )}
                {field(
                  "justification",
                  "Business justification",
                  null,
                  "text",
                  !simulation,
                )}
                {simulation ? (
                  <>
                    {field("proposal", "Proposed version", revs)}
                    {field("time", "Hypothetical time", null, "datetime-local")}
                    {field("level", "Hypothetical classification", o.levels)}
                    {field("kind", "Memory type", [
                      "Knowledge Segment",
                      "Reference Memory",
                      "Document Memory",
                    ])}
                  </>
                ) : (
                  field(
                    "hours",
                    "Hours · maximum " + o.hours,
                    null,
                    "number",
                    true,
                  )
                )}
              </div>
            </>,
            () => {
              if (simulation) {
                const { hours, ...body } = data;
                run(
                  async () =>
                    result((await api.post(root + "simulate", body)).data),
                  "Simulation complete",
                );
              } else
                run(
                  () => api.post(root + "access-requests", data),
                  "Request submitted",
                  () => set(defaultRequest),
                );
            },
            simulation ? "Simulate" : "Submit request",
          )}
          {simulation && (
            <section className="card stack">
              <h2>Current and proposed outcomes</h2>
              {answer ? (
                <Facts data={answer} />
              ) : (
                <p>
                  Select a subject and a version. Current scan and approval
                  checks apply. Deny takes precedence over review and allow.
                </p>
              )}
            </section>
          )}
        </div>
      )}
      {["grants", "requests"].includes(tab) && (
        <Grid
          items={requests.filter((x) => tab === "requests" || x.grant)}
          columns={[
            "Resource",
            "Requester",
            "Purpose",
            "Operation",
            "Status",
            "Scope",
            "Actions",
          ]}
          render={(x) => {
            const g = tab === "grants" ? x.grant : null,
              pending = x.status === "Pending";
            return [
              doc(x.version),
              person(x.subject),
              purpose(x.purpose),
              x.operation,
              g ? active(g) : x.status,
              g ? timestamp(g.expires) : x.hours + "h",
              <div className="tools">
                {view(x)}
                {g
                  ? o.admin &&
                    active(g) === "Active" &&
                    action("Revoke", () => submit("grants/" + g.id + "/revoke"))
                  : pending &&
                    (x.subject === o.uid
                      ? action("Cancel", () =>
                          submit("access-requests/" + x.id + "/cancel"),
                        )
                      : o.admin && (
                          <>
                            {action("Approve", () => {
                              const hours = prompt(
                                "Grant hours · maximum " + x.hours,
                                String(x.hours),
                              );
                              if (hours)
                                submit("access-requests/" + x.id + "/approve", {
                                  hours: Number(hours),
                                });
                            })}
                            {action("Reject", () =>
                              submit("access-requests/" + x.id + "/reject"),
                            )}
                          </>
                        ))}
              </div>,
            ];
          }}
        />
      )}
      {tab === "settings" && (
        <>
          <section className="card stack">
            <h2>Enforcement readiness</h2>
            <p>
              Enforce requires a current classification, authorized purpose and
              matching allow for each protected operation, including worker
              operations. Unbound chats may lose access.
            </p>
            <Facts data={o.health} />
          </section>
          <Settings c={c} submit={submit} />
          {form(
            "Emergency restriction",
            <div className="fw-fields">
              {field(
                "scope",
                "Pause",
                [
                  "Generation",
                  "Retrieval",
                  "Responses",
                  "Source",
                  "Classification",
                ],
                "text",
                true,
              )}
              {["Source", "Classification"].includes(data.scope) &&
                field(
                  "target",
                  "Target",
                  data.scope === "Source" ? c.sources : o.levels,
                  "text",
                  true,
                )}
              {field("hours", "Hours", null, "number", true)}
            </div>,
            () => {
              if (
                confirm(
                  "Apply this restriction immediately, including in Monitor?",
                )
              )
                submit(
                  "emergency",
                  {
                    scope: data.scope,
                    hours: data.hours,
                    target: ["Source", "Classification"].includes(data.scope)
                      ? data.target
                      : "",
                  },
                  "Activate emergency",
                );
            },
            "Activate restriction",
          )}
          <Grid
            items={c.emergencies}
            columns={["Scope", "Reason", "End", "Status"]}
            render={(x) => [
              x.scope,
              x.reason,
              timestamp(x.expires),
              x.released
                ? "Released"
                : active(x) === "Expired"
                  ? "Expired"
                  : action("Release", () =>
                      submit("emergency/" + x.id + "/release"),
                    ),
            ]}
          />
        </>
      )}
    </>
  );
}
function Settings({ c, submit }) {
  const { hours, retention, requests, notifications, mode } = c;
  const [data, set] = useState({
    hours,
    retention,
    requests,
    notifications,
    mode,
  });
  const field = inputForm(data, set);
  return (
    <form
      className="card stack"
      onSubmit={(e) => {
        e.preventDefault();
        if (
          confirm(
            "Apply " +
              data.mode +
              " mode and retain decisions for " +
              data.retention +
              " days? Older decisions will be removed.",
          )
        )
          submit("settings", data, "Save settings", () => {}, "patch");
      }}
    >
      <h2>Enforcement and retention</h2>
      <div className="fw-fields">
        {field("mode", "Mode", ["Monitor", "Enforce"], "text", true)}
        {field("hours", "Maximum grant hours", null, "number")}
        {field("retention", "Decision retention days", null, "number")}
        {field("requests", "Allow requests", null, "check")}
        {field("notifications", "Send notifications", null, "check")}
      </div>
      <Button>Save settings</Button>
    </form>
  );
}

export function Firewall() {
  const tab = useLocation().pathname.split("/")[2] || "overview";
  const overview = useData(root + "overview", true, 30000);
  const o = overview.data,
    admin = o?.admin;
  const me = useData("/auth/me");
  const settings = useData(root + "settings", !!admin);
  const impact = useData(root + "readiness", !!admin && tab === "settings");
  const docs = useData(
    root + "classifications",
    ["policies", "classifications", "requests", "grants", "simulator"].includes(
      tab,
    ),
  );
  const purposes = useData(root + "purposes", !!admin);
  const policies = useData(
    root + "policies",
    !!admin && ["policies", "simulator"].includes(tab),
  );
  const requests = useData(
    root + "access-requests",
    ["requests", "grants"].includes(tab),
    15000,
  );
  if (!o || overview.isError) return <Busy query={overview} />;
  const tabs = [
    "overview",
    ...(admin ? ["policies", "purposes"] : []),
    "classifications",
    "decisions",
    "requests",
    "grants",
    ...(admin ? ["simulator", "settings"] : []),
  ];
  const waiting = [settings, docs, purposes, policies, requests, impact].find(
    (q) => (q.isFetching && !q.data) || q.isError,
  );
  return (
    <div className="fw stack">
      <Head
        title="Memory Firewall"
        sub="Control how approved knowledge is used across memory and AI."
      >
        {admin && (
          <div className="tools">
            {tab === "overview" && (
              <Link className="row" to={base + "policies?new=1"}>
                <Plus />
                Create policy
              </Link>
            )}
            <Link className="row" to={base + "simulator"}>
              <Scale />
              Simulate decision
            </Link>
          </div>
        )}
      </Head>
      <div className="fw-status">
        <ShieldCheck />
        <strong>{o.mode} mode</strong>
        <span>Revision {o.revision}</span>
        {admin && (
          <span>
            Engine {o.health.engine} · {o.health.database}
          </span>
        )}
        <span>
          {o.mode === "Monitor"
            ? "Policy outcomes are hypothetical. Mandatory checks remain active."
            : "Access policies are enforced."}
        </span>
        {!!o.health.emergencies && <Badge>Emergency restrictions active</Badge>}
      </div>
      <nav className="tabs" aria-label="Memory firewall">
        {tabs.map((t) => (
          <Link
            key={t}
            aria-current={tab === t ? "page" : undefined}
            to={base + t}
          >
            {words(t)}
          </Link>
        ))}
      </nav>
      {tab === "overview" ? (
        <>
          <Overview o={o} admin={admin} />
          <h2>Recent decisions</h2>
          <Decisions o={o} />
        </>
      ) : tab === "decisions" ? (
        <Decisions o={o} />
      ) : !tabs.includes(tab) ? (
        <Empty>Page unavailable</Empty>
      ) : waiting ? (
        <Busy query={waiting} />
      ) : (
        <Management
          tab={tab}
          o={{ ...o, health: impact.data || o.health, uid: me.data?.id }}
          c={settings.data || {}}
          docs={docs.data || []}
          purposes={purposes.data || { items: [] }}
          policies={policies.data || []}
          requests={requests.data || []}
        />
      )}
    </div>
  );
}
