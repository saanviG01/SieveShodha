import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  useData,
  Busy,
  Head,
  Button,
  Select,
  date,
  Empty,
  useFilter,
  Pager,
} from "../shared";
import { Hash } from "./Processing";
const labels = {
  equal: "Unchanged",
  insert: "+ Added",
  delete: "− Removed",
  replace: "± Modified",
};
export default function Compare() {
  const { id } = useParams(),
    path = "/documents/" + id,
    [params] = useSearchParams(),
    f = useFilter(),
    query = useData(path + "/versions?" + f.query),
    versions = query.data?.items || [],
    [a, left] = useState(params.get("left")),
    [b, right] = useState(params.get("right")),
    [unified, view] = useState(false),
    [only, filter] = useState(false),
    [q, search] = useState(""),
    [index, move] = useState(-1);
  const l = a || versions[1]?.id,
    r = b || versions[0]?.id,
    diff = useData(
      path + "/versions/compare?left=" + l + "&right=" + r,
      !!l && !!r && l !== r,
    ),
    data = diff.data;
  const rows =
    data?.rows.filter(
      (row) =>
        (!only || row.kind !== "equal") &&
        [...row.left, ...row.right]
          .join(" ")
          .toLowerCase()
          .includes(q.toLowerCase()),
    ) || [];
  function jump(delta) {
    const ids = rows.flatMap((r, i) => (r.kind === "equal" ? [] : [i]));
    if (!ids.length) return;
    const n =
      ids[
        ids.indexOf(index) < 0
          ? delta > 0
            ? 0
            : ids.length - 1
          : (ids.indexOf(index) + ids.length + delta) % ids.length
      ];
    move(n);
    document.getElementById("diff" + n)?.scrollIntoView({ block: "center" });
  }
  return (
    <>
      <Head
        title="Compare versions"
        sub="Changes show differences in normalized text and source records."
      >
        <Link to={path + "?tab=Version+History"}>Version history</Link>
      </Head>
      <section className="card stack">
        <div className="two">
          {[l, r].map((value, i) => (
            <div key={i}>
              <label>
                {i ? "New version" : "Previous version"}
                <Select
                  label={i ? "New version" : "Previous version"}
                  value={value || ""}
                  onChange={(e) => (i ? right : left)(e.target.value)}
                  values={[
                    ...versions,
                    ...(!versions.some((v) => v.id === value) && value
                      ? [{ id: value, number: "selected" }]
                      : []),
                  ].map((v) => ({
                    id: v.id,
                    name: "v" + v.number + " · " + (v.filename || v.id),
                  }))}
                />
              </label>
              {data && <Info v={i ? data.right : data.left} />}
            </div>
          ))}
        </div>
        {query.data?.total > 10 && <Pager f={f} total={query.data.total} />}
        {!query.data ? (
          <Busy query={query} />
        ) : l === r || !l ? (
          <Empty>Select two different versions</Empty>
        ) : !data ? (
          <Busy query={diff} />
        ) : (
          <>
            <div className="tools">
              {["words", "characters", "chunks"].map((k) => {
                const n = data.right[k] - data.left[k];
                return (
                  <b key={k}>
                    {n > 0 ? "+" : ""}
                    {n} {k}
                  </b>
                );
              })}
            </div>
            <details>
              <summary>Metadata and source changes</summary>
              <ChangedFields before={data.left} after={data.right} />
            </details>
            <div className="filters">
              <input
                placeholder="Search comparison"
                value={q}
                onChange={(e) => search(e.target.value)}
              />
              <Button variant="outline" onClick={() => view(!unified)}>
                {unified ? "Side by side" : "Unified view"}
              </Button>
              <label className="check">
                <input
                  type="checkbox"
                  checked={only}
                  onChange={() => filter(!only)}
                />
                Show changes only
              </label>
              <Button variant="outline" onClick={() => jump(-1)}>
                Previous difference
              </Button>
              <Button onClick={() => jump(1)}>Next difference</Button>
            </div>
            {!rows.length && <Empty>No matching differences</Empty>}
            {rows.map((row, i) => (
              <article
                key={i}
                id={"diff" + i}
                className={"diff " + row.kind + (index === i ? " focus" : "")}
              >
                <b>{labels[row.kind]}</b>
                {row.kind === "equal" ? (
                  <details>
                    <summary>
                      Expand unchanged lines ({row.left.length})
                    </summary>
                    <pre>{row.left.join("\n")}</pre>
                  </details>
                ) : (
                  <div className={unified ? "" : "two"}>
                    <pre>{row.left.map((x) => "− " + x).join("\n")}</pre>
                    <pre>{row.right.map((x) => "+ " + x).join("\n")}</pre>
                  </div>
                )}
              </article>
            ))}
          </>
        )}
      </section>
    </>
  );
}
function ChangedFields({ before, after }) {
  function flatten(input, prefix = "", fields: Record<string, string> = {}) {
    for (const [key, value] of Object.entries(input)) {
      const label = prefix + key.replaceAll("_", " ");
      if (value && typeof value === "object")
        flatten(value, label + " / ", fields);
      else if (value != null && value !== "") fields[label] = String(value);
    }
    return fields;
  }
  const [a, b] = [before, after].map((v) =>
    flatten({
      filename: v.filename,
      size: v.size,
      format: v.kind,
      ...v.provenance,
      captured: null,
      properties: v.info.properties,
    }),
  );
  const changed = [...new Set([...Object.keys(a), ...Object.keys(b)])].filter(
    (k) => a[k] !== b[k],
  );
  return changed.length ? (
    <div>
      {changed.map((k) => (
        <div key={k} className="line">
          <b>{k}</b>
          <div className="two">
            <div>− {a[k] || "—"}</div>
            <div>+ {b[k] || "—"}</div>
          </div>
        </div>
      ))}
    </div>
  ) : (
    <p>No metadata or source differences.</p>
  );
}
function Info({ v }) {
  return (
    <>
      <small>
        {date(v.created, true)} · {v.by}
      </small>
      <Hash value={v.sha256} />
    </>
  );
}
