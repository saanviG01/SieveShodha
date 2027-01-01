import { Link } from "react-router-dom";
import { useData, Busy, Button, Badge, api, run } from "../shared";
import { Database, ArrowUpRight } from "lucide-react";

export function DocumentMemory({ path, vid }) {
  const q = useData(path + "/memory-eligibility?vid=" + vid, true, 5000),
    d = q.data;
  if (!d) return <Busy query={q} />;
  const busy = ["Queued", "Processing"].includes(d.job?.status);
  return (
    <section className="card stack my-4">
      <div className="between">
        <h2>AI memory</h2>
        <Badge>{d.eligible ? "Eligible" : "Unavailable"}</Badge>
      </div>
      {d.reasons.map((r) => (
        <p key={r.code}>{r.message}</p>
      ))}
      {d.job && (
        <Link to="/embedding-jobs">
          {d.job.status} · {d.job.stage} · {d.job.done}/{d.job.total} segments
        </Link>
      )}
      <div className="tools">
        <Button
          disabled={!d.eligible || busy}
          onClick={() =>
            run(
              () =>
                api.post(
                  path +
                    (d.count
                      ? "/regenerate-embeddings"
                      : "/generate-memory?vid=" + vid),
                ),
              "Memory job requested",
            )
          }
        >
          {d.count ? "Regenerate embeddings" : "Generate memory"}
        </Button>
        <Link to={"/memory-library?document_id=" + path.split("/").pop()}>
          View memories ({d.count})
        </Link>
        <Link to={"/semantic-search?document_id=" + path.split("/").pop()}>
          Search document
        </Link>
      </div>
    </section>
  );
}

export function MemoryStats() {
  const q = useData("/dashboard/memory", true, 30000),
    d = q.data;
  if (!d) return <Busy query={q} />;
  return (
    <section className="card stack my-4">
      <div className="between">
        <h2>AI memory</h2>
        <Link className="row" to="/memory-library">
          Open library <ArrowUpRight />
        </Link>
      </div>
      <div className="memMetrics">
        {[
          [d.total, "Memories"],
          [d.states.Active || 0, "Active"],
          [d.embeddings, "Embedding versions"],
          [d.requests, "Your searches"],
        ].map(([v, k]) => (
          <div key={k}>
            <strong>{v}</strong>
            <small>{k}</small>
          </div>
        ))}
      </div>
      {Object.entries({
        Status: d.states,
        Categories: d.categories,
        Sources: d.sources,
        Jobs: d.jobs,
        Retrieval: d.modes,
      }).map(
        ([name, group]: any) =>
          Object.keys(group).length > 0 && (
            <div className="tools" key={name}>
              <b>{name}</b>
              {Object.entries(group).map(([k, n]: any) => (
                <span key={k}>
                  {k} · {n}
                </span>
              ))}
            </div>
          ),
      )}
    </section>
  );
}
export function MemorySettings() {
  const q = useData("/settings/memory");
  if (!q.data) return <Busy query={q} />;
  return (
    <form
      className="card stack my-4"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        run(() =>
          api.put(
            "/settings/memory",
            Object.fromEntries(
              Object.keys(q.data).map((k) => [
                k,
                typeof q.data[k] === "boolean"
                  ? f.has(k)
                  : k === "mode"
                    ? f.get(k)
                    : Number(f.get(k)),
              ]),
            ),
          ),
        );
      }}
    >
      <h2 className="row">
        <Database /> AI Memory Settings
      </h2>
      <p>
        Manual approval, matching file fingerprints and access checks are always
        required.
      </p>
      <div className="memFields">
        {Object.entries({
          verified_source: "Require verified source",
          automatic: "Generate on approval",
          retention_days: "Log retention days",
          batch: "Batch size",
          retries: "Retries",
          top_k: "Default result count",
          minimum: "Minimum cosine similarity",
          similar: "Similar candidate threshold",
          mode: "Default search mode",
        }).map(([k, label]) => (
          <label key={k}>
            {label}
            {typeof q.data[k] === "boolean" ? (
              <input type="checkbox" name={k} defaultChecked={q.data[k]} />
            ) : k === "mode" ? (
              <select name={k} defaultValue={q.data[k]}>
                {["semantic", "keyword", "hybrid"].map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
            ) : (
              <input
                required
                name={k}
                type="number"
                min={
                  k === "retries"
                    ? 0
                    : ["batch", "top_k", "retention_days"].includes(k)
                      ? 1
                      : -1
                }
                max={
                  { retention_days: 365, batch: 32, top_k: 50, retries: 4 }[
                    k
                  ] || 1
                }
                step={["minimum", "similar"].includes(k) ? 0.01 : 1}
                defaultValue={q.data[k]}
              />
            )}
          </label>
        ))}
      </div>
      <Button>Save memory settings</Button>
    </form>
  );
}
