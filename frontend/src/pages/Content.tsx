import { useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowDown,
  ZoomIn,
  ZoomOut,
  Maximize2,
  FileText,
  Database,
  Layers,
  Blocks,
  FileCheck,
  AlignLeft,
} from "lucide-react";
import {
  useData,
  Busy,
  Button,
  Pager,
  useFilter,
  Empty,
  Icon,
  api,
  run,
  toast,
  date,
  Modal,
  Confirm,
  bytes,
  Badge,
} from "../shared";
import {
  Versions,
  Queue,
  Properties,
  VerifyButton,
  Hash,
  copy,
  pathFor,
} from "./Processing";

function Reader({ v, path, offset }) {
  const [raw, toggle] = useState(false),
    [size, resize] = useState(16),
    [wide, expand] = useState(false),
    [start, set] = useState(offset),
    [q, search] = useState(""),
    [match, move] = useState(0),
    [number, jump] = useState(0);
  const params = "?vid=" + v.id + "&raw=" + raw,
    query = useData(
      path +
        "/content" +
        params +
        "&offset=" +
        start +
        "&q=" +
        encodeURIComponent(q) +
        "&match=" +
        match +
        "&number=" +
        number,
    ),
    r = query.data,
    url = path + "/content/download" + params;
  const go = (n) => {
    set(n);
    jump(0);
    search("");
    move(0);
  };
  return (
    <section className={"card stack " + (wide ? "reading" : "")}>
      <div className="between">
        <h2>{raw ? "Raw text" : "Normalized text"}</h2>
        <Button variant="outline" onClick={() => expand(!wide)}>
          {wide ? "Close reading view" : "Expand"}
        </Button>
      </div>
      <div className="tools">
        <label className="check">
          <input
            type="checkbox"
            checked={raw}
            onChange={() => {
              go(0);
              toggle(!raw);
            }}
          />
          Raw text
        </label>
        {v.pages && (
          <label>
            Page{" "}
            <select
              aria-label="PDF page"
              value={number}
              onChange={(e) => {
                go(0);
                jump(+e.target.value);
              }}
            >
              <option value="0">Start</option>
              {Array.from({ length: v.pages }, (_, i) => (
                <option key={i}>{i + 1}</option>
              ))}
            </select>
          </label>
        )}
        <Button
          variant="outline"
          disabled={size <= 12}
          onClick={() => resize(size - 2)}
        >
          A−
        </Button>
        <Button
          variant="outline"
          disabled={size >= 30}
          onClick={() => resize(size + 2)}
        >
          A+
        </Button>
        <button
          className="link"
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => {
            const selection = window.getSelection()?.toString();
            if (selection) copy(selection);
            else toast("Select text first");
          }}
        >
          Copy selection
        </button>
        <button
          className="link"
          onClick={async () => {
            try {
              await copy(
                (
                  await api.get(url, {
                    responseType: "text",
                    transformResponse: (x) => x,
                  })
                ).data,
              );
            } catch {
              toast.error("Copy failed");
            }
          }}
        >
          Copy all
        </button>
        <a href={"/api/v1" + url}>Download TXT</a>
      </div>
      <div className="filters">
        <input
          placeholder="Search text"
          aria-label="Search text"
          value={q}
          onChange={(e) => {
            search(e.target.value);
            move(0);
            jump(0);
          }}
        />
        {q && r && (
          <>
            <span>
              {r.matches
                ? (((match % r.matches) + r.matches) % r.matches) +
                  1 +
                  " / " +
                  r.matches
                : "No matches"}
            </span>
            <Button
              variant="outline"
              disabled={!r.matches}
              onClick={() => move(match - 1)}
            >
              Previous match
            </Button>
            <Button
              variant="outline"
              disabled={!r.matches}
              onClick={() => move(match + 1)}
            >
              Next match
            </Button>
          </>
        )}
      </div>
      {!r ? (
        <Busy query={query} />
      ) : (
        <>
          <p>
            {v.words} normalized words · {r.length} characters · offset{" "}
            {r.start}
          </p>
          <pre className="paper" style={{ fontSize: size }}>
            {r.hit === null ? (
              r.text ||
              (number ? "No text on this page." : "No extractable text.")
            ) : (
              <>
                {Array.from(r.text)
                  .slice(0, r.hit - r.start)
                  .join("")}
                <mark>
                  {Array.from(r.text)
                    .slice(
                      r.hit - r.start,
                      r.hit - r.start + Array.from(q).length,
                    )
                    .join("")}
                </mark>
                {Array.from(r.text)
                  .slice(r.hit - r.start + Array.from(q).length)
                  .join("")}
              </>
            )}
          </pre>
          <div className="between">
            <Button
              variant="outline"
              disabled={!r.start && number <= 1}
              onClick={() => {
                if (number > 1 && !start) {
                  jump(number - 1);
                } else if (number) set(Math.max(0, start - 10000));
                else go(Math.max(0, r.start - 10000));
              }}
            >
              Earlier text
            </Button>
            <Button
              variant="outline"
              disabled={
                r.start + 10000 >= r.page_end && (!number || number >= v.pages)
              }
              onClick={() => {
                if (!number) go(r.start + 10000);
                else if (r.start + 10000 < r.page_end) set(r.start + 10000);
                else {
                  set(0);
                  jump(number + 1);
                }
              }}
            >
              Later text
            </Button>
          </div>
        </>
      )}
    </section>
  );
}

function ChunkList({ path, v }) {
  const f = useFilter(),
    query = useData(path + "/chunks?vid=" + v.id + "&" + f.query);
  return (
    <section className="card stack">
      <h2>Document Chunks</h2>
      <p>Embeddings — Planned for Phase 3</p>
      <div className="filters">
        <input
          placeholder="Search chunks"
          aria-label="Search chunks"
          {...f.props("q")}
        />
        {v.pages && (
          <input
            placeholder="Page"
            type="number"
            min="1"
            max={v.pages}
            {...f.props("number")}
          />
        )}
      </div>
      {!query.data ? (
        <Busy query={query} />
      ) : (
        <>
          {!query.data.total && <Empty>No matching chunks</Empty>}
          {query.data.items.map((r) => (
            <article className="line" key={r.id}>
              <div className="between">
                <h3>
                  Chunk {r.position}
                  {r.heading && " · " + r.heading}
                </h3>
                <button className="link" onClick={() => copy(r.body)}>
                  Copy text
                </button>
              </div>
              <p>
                {r.tokens} tokens · {r.words} words · {r.characters} characters
              </p>
              <small>
                {r.source || "No source"} ·{" "}
                {r.first_page &&
                  "Pages " + r.first_page + "–" + r.last_page + " · "}
                Sections {r.first_section}–{r.last_section}
              </small>
              <details>
                <summary>
                  {r.body.slice(0, 140)}
                  {r.body.length > 140 ? "…" : ""}
                </summary>
                <pre>{r.body}</pre>
                <Properties
                  data={{
                    id: r.id,
                    start: r.start,
                    end: r.end,
                    configuration: r.configuration,
                  }}
                />
              </details>
              <Hash value={r.sha256} />
              <Link to={pathFor(v, "Extracted Content") + "&offset=" + r.start}>
                Open original location
              </Link>
            </article>
          ))}
          <Pager f={f} total={query.data.total} />
        </>
      )}
    </section>
  );
}

function Integrity({ path, v }) {
  const f = useFilter(),
    query = useData(path + "/integrity/history?vid=" + v.id + "&" + f.query);
  return (
    <section className="card stack">
      <div className="between">
        <h2>File integrity</h2>
        <Badge>{v.integrity}</Badge>
      </div>
      {v.blocked && (
        <p role="alert">This version needs review before future ingestion.</p>
      )}
      <p>
        A match confirms that file bytes match the recorded baseline. It
        provides no assurance of safety or trustworthiness.
      </p>
      <div>
        Original SHA-256 · {date(v.fingerprinted, true)}
        <Hash value={v.sha256} />
      </div>
      <VerifyButton v={v} />
      <h3>Verification history</h3>
      {!query.data ? (
        <Busy query={query} />
      ) : (
        <>
          {!query.data.total && <Empty>No checks recorded.</Empty>}
          {query.data.items.map((r) => (
            <div className="line" key={r.id}>
              <Badge>{r.result}</Badge> {r.by} · {date(r.created, true)}
              <Hash value={r.calculated} />
            </div>
          ))}
          <Pager f={f} total={query.data.total} />
        </>
      )}
    </section>
  );
}
function Activity({ d }) {
  return (
    <section className="card">
      <h2>Activity history</h2>
      {d.history.map((r) => (
        <div className="line" key={r.id}>
          {r.action}{" "}
          <small>
            {r.by} · {date(r.created, true)} {r.version && " · " + r.version}
          </small>
        </div>
      ))}
    </section>
  );
}
function Provenance({ d, v, path }) {
  const [zoom, set] = useState(1),
    [node, choose] = useState(0),
    [list, toggle] = useState(false);
  const query = useData(path + "/provenance?vid=" + v.id);
  if (!query.data) return <Busy query={query} />;
  const source = v.provenance.source;
  const nodes: any[] = [
    ...(source ? [[Database, "Knowledge source", source.name, source]] : []),
    [
      FileText,
      "Document",
      d.title,
      { id: d.id, created: d.created, owner: d.uploader },
    ],
    [
      Layers,
      "Version " + v.number,
      v.filename,
      {
        uploaded: v.created,
        by: v.by,
        sha256: v.sha256,
        restored_from: v.restored,
        source_capture: v.provenance.captured,
        review: v.review,
        decisions: d.reviews.filter((r) => r.version === v.id),
      },
    ],
    ...(v.info
      ? [
          [
            FileCheck,
            "Extraction",
            v.info.engine,
            { id: v.extraction, processed: v.processed, ...v.info },
          ],
          [
            AlignLeft,
            "Normalized content",
            v.words + " words",
            {
              sha256: v.normalized_sha256,
              normalization: v.info.normalization,
              characters: v.characters,
            },
          ],
          ...(v.chunks
            ? [
                [
                  Blocks,
                  "Chunks",
                  v.chunks + " recorded",
                  {
                    count: v.chunks,
                    tokenizer: v.settings?.tokenizer,
                    strategy: v.settings?.strategy,
                    tokens: v.settings?.chunk_size,
                    overlap: v.settings?.overlap,
                    configuration: v.settings?.configuration,
                  },
                ],
              ]
            : []),
        ]
      : []),
  ];
  return (
    <>
      <div className="two">
        <section className="card">
          <div className="tools">
            <Icon
              label="Zoom out"
              onClick={() => set(Math.max(0.5, zoom - 0.1))}
            >
              <ZoomOut />
            </Icon>
            <Icon label="Zoom in" onClick={() => set(Math.min(2, zoom + 0.1))}>
              <ZoomIn />
            </Icon>
            <Icon
              label="Fit to screen"
              onClick={() => {
                set(0.8);
                toggle(false);
              }}
            >
              <Maximize2 />
            </Icon>
            <button className="link" onClick={() => toggle(!list)}>
              {list ? "Graph" : "List"}
            </button>
          </div>
          <div className="scroll">
            <ol
              className={list ? "" : "flow"}
              style={{ zoom: list ? 1 : zoom }}
            >
              {nodes.map(([Glyph, label, title], i) => (
                <li key={label}>
                  {i > 0 && !list && <ArrowDown />}
                  <button aria-pressed={i === node} onClick={() => choose(i)}>
                    <Glyph />
                    <span>
                      {label}
                      <small>{title}</small>
                    </span>
                  </button>
                </li>
              ))}
            </ol>
          </div>
        </section>
        <section className="card">
          <h2>{nodes[node][1]}</h2>
          <Properties data={nodes[node][3]} />
          {!source && <p>No source was captured.</p>}
          {v.chunks > 0 && (
            <Link to={pathFor(v, "Document Chunks")}>Explore chunks</Link>
          )}
        </section>
      </div>
      <Activity
        d={{
          ...d,
          history: d.history
            .filter((r) => r.version === v.id || !r.version)
            .reverse(),
        }}
      />
    </>
  );
}
export function Revision({ path, close }) {
  const [busy, set] = useState(false);
  return (
    <Modal title="Upload new version" close={close}>
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const data = new FormData(e.currentTarget);
          set(true);
          await run(
            async () => {
              try {
                await api.post(path + "/versions", data);
              } catch (err) {
                const detail = (err as any).response?.data?.detail;
                if (
                  !detail?.allowed ||
                  !window.confirm(
                    "Identical file found. Create another version?",
                  )
                )
                  throw err;
                data.set("confirm", "true");
                await api.post(path + "/versions", data);
              }
            },
            "Version queued",
            close,
          );
          set(false);
        }}
      >
        <input name="file" type="file" required accept=".txt,.pdf,.docx" />
        <label>
          Version description
          <input name="description" maxLength={2000} />
        </label>
        <label>
          Change notes
          <textarea name="notes" maxLength={2000} />
        </label>
        <Button disabled={busy}>Upload revision</Button>
      </form>
    </Modal>
  );
}
export function Overview({ path, v }) {
  const [mode, set] = useState(""),
    duplicates = useData(path + "/duplicates?vid=" + v.id);
  return (
    <section className="card mb-4 stack">
      <div className="tools">
        <Badge>{v.processing}</Badge>
        <Badge>{v.integrity}</Badge>
        <span>
          {v.words ?? "—"} words · {v.characters ?? "—"} characters ·{" "}
          {v.chunks ?? "—"} chunks {v.pages ? "· " + v.pages + " pages" : ""}
        </span>
      </div>
      <div className="tools">
        <Button onClick={() => set("version")}>Upload new version</Button>
        <Button variant="outline" onClick={() => set("process")}>
          Reprocess
        </Button>
        <VerifyButton v={v} />
        <a href={"/api/v1" + path + "/versions/" + v.id + "/download"}>
          Download v{v.number}
        </a>
      </div>
      {duplicates.data?.items.map((r) => (
        <Link key={r.id} to={pathFor(r)}>
          {r.match} duplicate · {r.filename} v{r.number}
        </Link>
      ))}
      {mode === "version" && <Revision path={path} close={() => set("")} />}
      {mode === "process" && (
        <Confirm
          title="Process with current settings?"
          detail="The previous extraction remains available until new results are saved."
          close={() => set("")}
          action={() => api.post(path + "/reprocess?vid=" + v.id)}
        />
      )}
    </section>
  );
}
export const tabs = [
  "Overview",
  "Extracted Content",
  "Document Chunks",
  "Metadata",
  "Provenance",
  "Version History",
  "Integrity",
  "Processing History",
  "Activity",
  "Security Findings",
];
export function Panel({ tab, path, v, d, offset }) {
  if (!v.info && [tabs[1], tabs[2]].includes(tab))
    return (
      <section className="card">
        <Empty>No published extraction. {v.processing}</Empty>
        <Link to={pathFor(v, tabs[7])}>Processing history</Link>
      </section>
    );
  switch (tab) {
    case tabs[1]:
      return <Reader path={path} v={v} offset={offset} />;
    case tabs[2]:
      return <ChunkList path={path} v={v} />;
    case tabs[3]:
      return (
        <div className="two">
          {Object.entries({
            "File information": {
              filename: v.filename,
              size: bytes(v.size),
              mime: v.mime,
              by: v.by,
              uploaded: v.created,
            },
            "User metadata at capture": { ...v.provenance, source: undefined },
            "Extracted properties": v.info?.properties,
            "Source snapshot": v.provenance.source,
            "Processing metadata": {
              ...v.info,
              properties: undefined,
              settings: v.settings,
            },
            "Technical properties": {
              algorithm: v.algorithm,
              file: v.sha256,
              raw: v.raw_sha256,
              normalized: v.normalized_sha256,
              created: v.fingerprinted,
            },
          }).map(([key, value]) => (
            <section className="card" key={key}>
              <h2>{key}</h2>
              {value ? (
                <Properties data={JSON.parse(JSON.stringify(value))} />
              ) : (
                <p>Unavailable</p>
              )}
            </section>
          ))}
        </div>
      );
    case tabs[4]:
      return <Provenance d={d} path={path} v={v} />;
    case tabs[5]:
      return <Versions document={d.id} />;
    case tabs[6]:
      return <Integrity path={path} v={v} />;
    case tabs[7]:
      return (
        <>
          <details className="card mb-4">
            <summary>Published extraction and configuration</summary>
            <Properties data={{ ...v.info, ...v.settings }} />
          </details>
          <Queue v={v} />
        </>
      );
    case tabs[8]:
      return <Activity d={d} />;
    default:
      return (
        <section className="card">
          <Empty>Security scanning will be available in a future phase.</Empty>
        </section>
      );
  }
}
