import { useRef, useState } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import {
  CloudUpload,
  FileText,
  Download,
  Trash2,
  Pencil,
  List,
  LayoutGrid,
  X,
  ArrowUpDown,
  Plus,
  Database,
  ShieldCheck,
} from "lucide-react";
import {
  api,
  client,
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
  run,
  error,
} from "../shared";
import { Security } from "./Scanner";
import { DocumentMemory } from "./MemoryPanels";
import { Overview, Panel, tabs, Revision } from "./Content";
import { states as processing, results } from "./Processing";
function UploadState({ id }) {
  const query = useData("/documents/" + id + "/processing-history", true, 4000),
    j = query.data?.items[0];
  return (
    <div className="tools">
      <Link to={"/documents/" + id}>Document details</Link>
      <Link to="/processing-queue">Processing Queue</Link>
      {j && (
        <span>
          {j.status} · {j.stage}
        </span>
      )}
    </div>
  );
}
const categories = [
    "Academic",
    "Research",
    "Policies",
    "Reports",
    "Technical",
    "Personal",
    "Other",
  ],
  states = ["Pending", "Approved", "Rejected"];
function Metadata({ d = {} }: any) {
  const sources = useData("/sources"),
    { u } = useApp();
  return (
    <>
      <label>
        Document title
        <input
          name="title"
          placeholder="Defaults to filename"
          maxLength={2000}
          defaultValue={d.title}
        />
      </label>
      <label>
        Description
        <textarea
          name="description"
          maxLength={2000}
          defaultValue={d.description}
        />
      </label>
      <div className="two">
        <label>
          Category
          <Select
            label="Category"
            values={categories}
            name="category"
            defaultValue={d.category || "Other"}
          />
        </label>
        <label>
          Source name
          {sources.data ? (
            <Select
              label="Source name"
              name="source"
              all="No source"
              defaultValue={d.source || ""}
              values={sources.data.filter((r) => r.owner === (d.owner || u.id))}
            />
          ) : (
            <span>Loading…</span>
          )}
        </label>
      </div>
      <label>
        Tags
        <input
          name="tags"
          maxLength={2000}
          placeholder="Separate with commas"
          defaultValue={d.tags}
        />
      </label>
    </>
  );
}
export function Upload() {
  const { config } = useApp(),
    input = useRef<HTMLInputElement>(null),
    abort = useRef<AbortController | null>(null);
  const [items, set] = useState<any[]>([]),
    [busy, working] = useState(false),
    [drag, hover] = useState(false);
  function add(files: FileList | null) {
    if (busy || !files) return;
    const rows: any[] = [];
    for (const file of Array.from(files)) {
      if (
        !file.size ||
        file.size > config.mb * 1048576 ||
        !config.types.includes(file.name.split(".").pop()?.toLowerCase())
      )
        toast.error(file.name + " — check file type and size.");
      else rows.push({ file, id: crypto.randomUUID(), progress: 0 });
    }
    set((old) => [...old, ...rows]);
  }
  async function send(e) {
    e.preventDefault();
    const form = e.currentTarget;
    working(true);
    const c = (abort.current = new AbortController());
    for (const row of items) {
      if (c.signal.aborted || row.done) continue;
      const patch = (data) =>
        set((old) => old.map((r) => (r.id === row.id ? { ...r, ...data } : r)));
      const data = new FormData(form);
      data.set("file", row.file);
      if (!data.get("source")) data.delete("source");
      try {
        patch({ message: "Uploading…", progress: 0 });
        if (row.confirm) data.set("confirm", "true");
        const result = await api.post("/documents", data, {
          signal: c.signal,
          onUploadProgress: (e) =>
            patch({ progress: Math.round((e.progress || 0) * 100) }),
        });
        patch({
          doc: result.data.id,
          duplicate: null,
          done: true,
          progress: 100,
          message: "Uploaded",
        });
        toast.success(row.file.name + " uploaded");
      } catch (err) {
        const message = c.signal.aborted ? "Upload cancelled" : error(err);
        patch({
          message,
          duplicate: (err as any).response?.data?.detail?.document
            ? (err as any).response.data.detail
            : null,
        });
        toast.error(message);
      }
    }
    working(false);
    client.invalidateQueries();
  }
  return (
    <>
      <Head
        title="Upload Document"
        sub="Add documents to your knowledge library."
      >
        <Link to="/documents">View Documents</Link>
      </Head>
      <form className="two upload" onSubmit={send}>
        <section className="card">
          <h2>Select files</h2>
          <input
            ref={input}
            type="file"
            multiple
            hidden
            accept={config.types.map((t) => "." + t).join(",")}
            onChange={(e) => {
              add(e.target.files);
              e.target.value = "";
            }}
          />
          <div
            className={"drop " + (drag ? "drag" : "")}
            onDragOver={(e) => {
              e.preventDefault();
              hover(true);
            }}
            onDragLeave={() => hover(false)}
            onDrop={(e) => {
              e.preventDefault();
              hover(false);
              add(e.dataTransfer.files);
            }}
          >
            <CloudUpload />
            <h3>Drag and drop files here</h3>
            <p>
              {config.types.join(", ").toUpperCase()} · Up to {config.mb} MB per
              file
            </p>
            <Button
              variant="outline"
              disabled={busy}
              type="button"
              onClick={() => input.current?.click()}
            >
              Browse files
            </Button>
          </div>
          {items.map((r) => (
            <div className="line" key={r.id}>
              <div className="between">
                {r.file.name}
                <small>
                  {bytes(r.file.size)} {r.message}
                </small>
                <Icon
                  label="Remove file"
                  disabled={busy}
                  onClick={() => set(items.filter((i) => i !== r))}
                >
                  <X />
                </Icon>
              </div>
              {r.doc && <UploadState id={r.doc} />}
              {r.duplicate && (
                <div className="tools">
                  <Link to={"/documents/" + r.duplicate.document}>
                    View existing document
                  </Link>
                  <Link to={"/documents/" + r.duplicate.document + "?new=1"}>
                    Upload as version
                  </Link>
                  {r.duplicate.allowed && (
                    <label className="check">
                      <input
                        type="checkbox"
                        onChange={(e) =>
                          set(
                            items.map((i) =>
                              i === r ? { ...i, confirm: e.target.checked } : i,
                            ),
                          )
                        }
                      />
                      Allow separate upload on resubmit
                    </label>
                  )}
                  <button
                    type="button"
                    onClick={() => set(items.filter((i) => i !== r))}
                  >
                    Cancel
                  </button>
                </div>
              )}
              {(busy || r.message) && <progress max={100} value={r.progress} />}
            </div>
          ))}
        </section>
        <section className="card stack">
          <h2>Document information</h2>
          <p>Optional fields apply to all selected files.</p>
          <Metadata />
          <label>
            Change notes
            <input name="notes" maxLength={2000} />
          </label>
          <Button disabled={busy || !items.some((r) => !r.done)}>
            <CloudUpload />
            {busy ? "Uploading…" : "Upload documents"}
          </Button>
          {busy && (
            <Button
              type="button"
              variant="outline"
              onClick={() => abort.current?.abort()}
            >
              Cancel upload
            </Button>
          )}
        </section>
      </form>
    </>
  );
}
async function download(d) {
  try {
    const { data } = await api.get("/documents/" + d.id + "/download", {
      responseType: "blob",
    });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(data);
    a.download = d.filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 3000);
    client.invalidateQueries();
  } catch {
    toast.error("Unable to download document.");
  }
}
function Actions({ d, detail = false }: any) {
  const [mode, set] = useState(""),
    close = () => set(""),
    path = "/documents/" + d.id,
    go = useNavigate();
  return (
    <div className="row">
      {d.status === "Approved" && (
        <Link to={"/ai-workspace?document=" + d.id}>Chat with Document</Link>
      )}
      <Icon label="Download" onClick={() => download(d)}>
        <Download />
      </Icon>
      <Icon label="Edit metadata" onClick={() => set("edit")}>
        <Pencil />
      </Icon>
      <Icon label="Delete document" onClick={() => set("delete")}>
        <Trash2 />
      </Icon>
      {mode === "delete" && (
        <Confirm
          close={close}
          title="Delete document?"
          detail={
            "Permanently delete " +
            d.filename +
            " and all its versions, extractions and reviews?"
          }
          action={async () => {
            await api.delete(path);
            if (detail) go("/documents");
          }}
        />
      )}
      {mode === "edit" && (
        <Modal title="Edit metadata" close={close}>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              const data = Object.fromEntries(new FormData(e.currentTarget));
              run(
                () => api.patch(path, { ...data, source: data.source || null }),
                "Metadata updated",
                close,
              );
            }}
          >
            <Metadata d={d} />
            <p>Saving returns this document to Pending review.</p>
            <Button>Save changes</Button>
          </form>
        </Modal>
      )}
    </div>
  );
}
export function Documents() {
  const [params] = useSearchParams(),
    { prefs } = useApp(),
    f = useFilter(Object.fromEntries(params)),
    [grid, set] = useState(prefs.view === "grid"),
    sources = useData("/sources"),
    [selected, choose] = useState<string[]>([]),
    [hidden, hide] = useState<string[]>([]),
    [bulk, ask] = useState("");
  const result = useData("/documents?" + f.query, true, 8000),
    rows = result.data?.items;
  const title = (d) => (
    <Link className="row" to={"/documents/" + d.id}>
      <FileText />
      {d.title}
    </Link>
  );
  return (
    <>
      <Head title="Documents" sub="Browse and manage your knowledge library.">
        <Button asChild>
          <Link to="/upload-document">
            <CloudUpload />
            Upload Document
          </Link>
        </Button>
      </Head>
      <section className="card">
        <div className="filters">
          <input
            aria-label="Search documents"
            placeholder="Search by title or filename"
            {...f.props("q")}
          />
          <Select
            all="All types"
            label="Type"
            values={["pdf", "docx", "txt"]}
            {...f.props("kind")}
          />
          <Select
            label="Category"
            all="All categories"
            values={categories}
            {...f.props("category")}
          />
          <Select
            label="Status"
            all="All statuses"
            values={states}
            {...f.props("status")}
          />
          <Select
            label="Source"
            all="All sources"
            values={sources.data || []}
            {...f.props("source")}
          />
          <input type="date" aria-label="Upload date UTC" {...f.props("day")} />
          <Select
            label="Processing"
            all="All processing"
            values={processing}
            {...f.props("processing")}
          />
          <Select
            label="Integrity"
            all="All integrity"
            values={results}
            {...f.props("integrity")}
          />
          {["multiple", "duplicate"].map((k) => (
            <Select
              key={k}
              label={k}
              all={k === "multiple" ? "All versions" : "All duplicates"}
              values={[
                {
                  id: "true",
                  name:
                    k === "multiple" ? "Multiple versions" : "Has duplicate",
                },
                {
                  id: "false",
                  name: k === "multiple" ? "One version" : "No duplicates",
                },
              ]}
              {...f.props(k)}
            />
          ))}
          <button className="link" onClick={() => result.refetch()}>
            Refresh
          </button>
          <Icon
            label="List view"
            aria-pressed={!grid}
            onClick={() => set(false)}
          >
            <List />
          </Icon>
          <Icon label="Grid view" aria-pressed={grid} onClick={() => set(true)}>
            <LayoutGrid />
          </Icon>
        </div>
        <div className="tools mb-4">
          <details>
            <summary>Columns</summary>
            {[
              "Type",
              "Category",
              "Size",
              "Uploader",
              "Date",
              "Review",
              "Source",
              "Version",
              "Processing",
            ].map((k, i) => (
              <label className="check" key={k}>
                <input
                  type="checkbox"
                  checked={!hidden.includes(String(i + 3))}
                  onChange={(e) =>
                    hide(
                      e.target.checked
                        ? hidden.filter((x) => x !== String(i + 3))
                        : [...hidden, String(i + 3)],
                    )
                  }
                />
                {k}
              </label>
            ))}
          </details>
          {selected.length > 0 && (
            <>
              <b>{selected.length} selected</b>
              {["Reprocess", "Verify", "Download"].map((k) => (
                <button key={k} className="link" onClick={() => ask(k)}>
                  {k}
                </button>
              ))}
              <button onClick={() => choose([])}>Clear selection</button>
            </>
          )}
        </div>
        {bulk && (
          <Confirm
            title={bulk + " selected documents?"}
            detail={selected.length + " documents across selected pages."}
            close={() => ask("")}
            action={async () => {
              for (const id of selected) {
                if (bulk === "Download") {
                  await download((await api.get("/documents/" + id)).data);
                } else
                  await api.post(
                    "/documents/" +
                      id +
                      (bulk === "Verify" ? "/integrity/verify" : "/reprocess"),
                  );
              }
              choose([]);
            }}
          />
        )}
        {!rows ? (
          <Busy query={result} />
        ) : !rows.length ? (
          <Empty>
            No documents found. Upload a file or adjust your filters.
          </Empty>
        ) : grid ? (
          <div className="three">
            {rows.map((d) => (
              <article className="card stack" key={d.id}>
                {title(d)}
                <p>
                  {d.kind.toUpperCase()} · {bytes(d.size)} · {d.category}
                </p>
                <small>
                  {d.uploader} · {date(d.created)}
                </small>
                <Badge>{d.status}</Badge>
                <Link
                  className="block text-xs"
                  to={"/documents/" + d.id + "?tab=Security"}
                >
                  Scan - {d.current?.scan}
                </Link>
                <span>
                  v{d.current?.number} · {d.current?.processing}
                </span>
                <Actions d={d} />
              </article>
            ))}
          </div>
        ) : (
          <div className="scroll">
            <style>
              {hidden
                .filter((x) => /^\d+$/.test(x))
                .map((n) => ".docs tr > :nth-child(" + n + "){display:none}")
                .join("")}
            </style>
            <table className="docs">
              <thead>
                <tr>
                  <th>Select</th>
                  {[
                    "title",
                    "kind",
                    "category",
                    "size",
                    "uploader",
                    "created",
                    "status",
                  ].map((k, i) => (
                    <th key={k}>
                      <button
                        className="row"
                        onClick={() =>
                          f.update({
                            sort: k,
                            asc: f.filters.sort === k ? !f.filters.asc : true,
                          })
                        }
                      >
                        {
                          [
                            "Document name",
                            "Type",
                            "Category",
                            "File size",
                            "Uploaded by",
                            "Upload date",
                            "Status",
                          ][i]
                        }
                        <ArrowUpDown />
                      </button>
                    </th>
                  ))}
                  <th>Source</th>
                  <th>Version</th>
                  <th>Processing</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((d) => (
                  <tr key={d.id}>
                    <td>
                      <input
                        aria-label={"Select " + d.title}
                        type="checkbox"
                        checked={selected.includes(d.id)}
                        onChange={(e) =>
                          choose(
                            e.target.checked
                              ? [...selected, d.id]
                              : selected.filter((i) => i !== d.id),
                          )
                        }
                      />
                    </td>
                    <td>{title(d)}</td>
                    <td>{d.kind.toUpperCase()}</td>
                    <td>{d.category}</td>
                    <td>{bytes(d.size)}</td>
                    <td>{d.uploader}</td>
                    <td>{date(d.created)}</td>
                    <td>
                      <Badge>{d.status}</Badge>
                      <Link
                        className="block text-xs"
                        to={"/documents/" + d.id + "?tab=Security"}
                      >
                        Scan - {d.current?.scan}
                      </Link>
                    </td>
                    <td>{d.source_name || "—"}</td>
                    <td>v{d.current?.number}</td>
                    <td>
                      <Badge>{d.current?.processing}</Badge>
                    </td>
                    <td>
                      <Actions d={d} />
                      <div className="tools">
                        <Link
                          to={"/documents/" + d.id + "?tab=Extracted+Content"}
                        >
                          Text
                        </Link>
                        <Link
                          to={"/documents/" + d.id + "?tab=Processing+History"}
                        >
                          Jobs
                        </Link>
                        <Link to={"/documents/" + d.id + "?new=1"}>
                          New version
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {result.data && <Pager total={result.data.total} f={f} />}
      </section>
    </>
  );
}
import { DocumentAccess } from "./Firewall";
export function Details() {
  const { id } = useParams(),
    path = "/documents/" + id,
    [params, change] = useSearchParams(),
    tab = params.get("tab") || "Overview",
    vid = params.get("vid"),
    result = useData(path, true, 6000),
    version = useData(
      path + "/metadata" + (vid ? "?vid=" + vid : ""),
      true,
      6000,
    ),
    v = version.data,
    d = result.data,
    { u } = useApp();
  if (!d) return <Busy query={result} />;
  if (!v) return <Busy query={version} />;
  const current = v.id === d.current?.id;
  return (
    <>
      <Head title={d.title} sub={v.filename}>
        {current ? (
          <Actions d={d} detail />
        ) : (
          <Link to={path}>Go to current version</Link>
        )}
      </Head>
      <div className="tools mb-4">
        <Badge>
          {current ? "Current" : "Historical"} · v{v.number}
        </Badge>
        <span>{v.filename}</span>
        <Link to={"/memory-dependencies/graph?root=document:"+d.id}>View dependencies</Link>
        <Link to={"/memory-dependencies/lineage?root=version:"+v.id}>Trace version lineage</Link>
        <Link to={"/memory-dependencies/impact?root=version:"+v.id}>Analyze impact</Link>
      </div>
      <div className="tabs">
        {[...tabs, "Security", "Firewall"].map((t) => (
          <button
            key={t}
            aria-pressed={tab === t}
            onClick={() => change({ tab: t, ...(vid ? { vid } : {}) })}
          >
            {t}
          </button>
        ))}
      </div>
      {params.has("new") && <Revision path={path} close={() => change({})} />}
      {v.info?.warnings.map((w, i) => (
        <p role="alert" key={i}>
          {w}
        </p>
      ))}
      {tab === "Firewall" ? (
        <DocumentAccess version={v.id} />
      ) : tab === "Security" ? (
        <Security document={id} version={v.id} />
      ) : tab !== "Overview" ? (
        <Panel
          key={v.id + tab + v.extraction + (params.get("offset") || "")}
          tab={tab}
          path={path}
          v={v}
          d={d}
          offset={Number(params.get("offset")) || 0}
        />
      ) : (
        <>
          <Overview path={path} v={v} />
          <DocumentMemory path={path} vid={v.id} />
          <div className="two">
            <section className="card">
              <h2>Document details</h2>
              {Object.entries({
                "File type": v.kind.toUpperCase(),
                Size: bytes(v.size),
                Category: current ? d.category : v.provenance.category,
                Description: current ? d.description : v.provenance.description,
                Source: current ? d.source_name : v.source_name,
                Tags: current ? d.tags : v.provenance.tags,
                "Uploaded by": v.by,
                "Upload date": date(v.created, true),
                "Document ID": id,
                "Manual review": <Badge>{v.review}</Badge>,
                "Source at capture": v.provenance.source
                  ? v.provenance.source.verifier
                    ? "Manually Verified"
                    : "Unverified"
                  : "No linked source",
                "Scan status": <Badge>{v.scan}</Badge>,
              }).map(([key, v]) => (
                <div key={key} className="between line">
                  <p>{key}</p>
                  {v || "—"}
                </div>
              ))}
            </section>
            <section className="card stack">
              <h2>Manual review</h2>
              <p>
                Approval is a manual decision. It does not indicate a security
                scan.
              </p>
              {u.admin && (
                <form
                  key={v.id + v.review}
                  className="stack"
                  onSubmit={(e) => {
                    e.preventDefault();
                    const body = Object.fromEntries(
                      new FormData(e.currentTarget),
                    );
                    run(
                      () => api.post(path + "/review?vid=" + v.id, body),
                      "Review recorded",
                    );
                  }}
                >
                  <Select
                    label="Review decision"
                    values={states}
                    name="status"
                    defaultValue={v.review}
                  />
                  <label>
                    Comments
                    <textarea name="comments" />
                  </label>
                  <Button>Record review</Button>
                </form>
              )}
              {d.reviews
                .filter((r) => r.version === v.id)
                .map((r) => (
                  <div className="line" key={r.id}>
                    {r.by} · {r.status}
                    <small>{date(r.created, true)}</small>
                    {r.comments}
                  </div>
                ))}
            </section>
          </div>
        </>
      )}
    </>
  );
}
export function Sources() {
  const { u } = useApp(),
    query = useData("/sources"),
    [mode, set] = useState<any>(null),
    close = () => set(null),
    s = mode?.s;
  return (
    <>
      <Head title="Knowledge Sources" sub="Organize documents by their origin.">
        <Button onClick={() => set({})}>
          <Plus />
          Create source
        </Button>
      </Head>
      {!query.data ? (
        <Busy query={query} />
      ) : !query.data.length ? (
        <section className="card">
          <Empty>Create a source to organize your documents.</Empty>
        </section>
      ) : (
        <div className="three">
          {query.data.map((r) => (
            <article className="card stack" key={r.id}>
              <div className="between">
                <span className="tile">
                  <Database />
                </span>
                <Badge>{r.verifier ? "Verified manually" : "Unverified"}</Badge>
              </div>
              <h2>{r.name}</h2>
              <p>{r.description}</p>
              {r.details && (
                <details>
                  <summary>Source information</summary>
                  {Object.entries(r.details)
                    .filter(([, value]) => value)
                    .map(([field, value]) => (
                      <div key={field} className="line">
                        <b className="capitalize">{field}</b> · {String(value)}
                      </div>
                    ))}
                </details>
              )}
              <small>
                Created by {r.creator} · {date(r.created)}
              </small>
              {r.verifier && (
                <p>
                  {r.verified_by} · {date(r.verified_at)} — {r.notes}
                </p>
              )}
              <div className="between">
                <Link to={"/ai-workspace?source=" + r.id}>
                  Ask this Knowledge Source
                </Link>{" "}
                <Link to={"/documents?source=" + r.id}>
                  {r.count} documents
                </Link>
                <div className="row">
                  {u.admin && (
                    <Icon
                      label="Verify source"
                      onClick={() => set({ s: r, verify: true })}
                    >
                      <ShieldCheck />
                    </Icon>
                  )}
                  <Icon label="Edit source" onClick={() => set({ s: r })}>
                    <Pencil />
                  </Icon>
                  <Icon
                    label="Delete source"
                    disabled={!!r.count}
                    onClick={() => set({ s: r, remove: true })}
                  >
                    <Trash2 />
                  </Icon>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
      {mode &&
        (mode.remove ? (
          <Confirm
            title="Delete source?"
            detail={s.name}
            action={() => api.delete("/sources/" + s.id)}
            close={close}
          />
        ) : (
          <Modal
            title={
              mode.verify
                ? "Verify source"
                : s
                  ? "Edit source"
                  : "Create source"
            }
            close={close}
          >
            <form
              className="stack"
              onSubmit={(e) => {
                e.preventDefault();
                const body: any = Object.fromEntries(
                  new FormData(e.currentTarget),
                );
                if (!mode.verify) {
                  const { name, description, ...details } = body;
                  body.details = {
                    ...details,
                    published: details.published || null,
                  };
                  for (const k in details) delete body[k];
                }
                run(
                  () =>
                    mode.verify
                      ? api.post("/sources/" + s.id + "/verify", body)
                      : s
                        ? api.patch("/sources/" + s.id, body)
                        : api.post("/sources", body),
                  "Source saved",
                  close,
                );
              }}
            >
              {mode.verify ? (
                <label>
                  Supporting notes
                  <textarea maxLength={160} name="notes" required />
                </label>
              ) : (
                <>
                  <label>
                    Source name
                    <input
                      name="name"
                      maxLength={160}
                      required
                      defaultValue={s?.name}
                    />
                  </label>
                  <label>
                    Description
                    <textarea
                      name="description"
                      defaultValue={s?.description}
                    />
                  </label>
                  <label>
                    Source type
                    <Select
                      name="type"
                      label="Source type"
                      defaultValue={s?.details?.type || "Other"}
                      values={[
                        "Academic Paper",
                        "Research Publication",
                        "Official Website",
                        "Government Document",
                        "Organization Document",
                        "Technical Documentation",
                        "Internal Document",
                        "Personal Document",
                        "Other",
                      ]}
                    />
                  </label>
                  <label>
                    Acquisition method
                    <Select
                      label="Acquisition method"
                      name="acquisition"
                      defaultValue={s?.details?.acquisition}
                      values={[
                        "Manual Upload",
                        "Organization Submission",
                        "External Reference",
                        "Internal Creation",
                        "Other",
                      ]}
                    />
                  </label>
                  {[
                    "organization",
                    "author",
                    "publisher",
                    "url",
                    "published",
                    "reference",
                    "supporting",
                  ].map((k) => (
                    <label key={k} className="capitalize">
                      {k === "supporting" ? "Supporting notes" : k}
                      <input
                        name={k}
                        maxLength={2000}
                        type={k === "published" ? "date" : "text"}
                        defaultValue={s?.details?.[k]}
                      />
                    </label>
                  ))}
                  {s?.verifier && <p>Editing clears manual verification.</p>}
                </>
              )}
              <Button>Save source</Button>
            </form>
          </Modal>
        ))}
    </>
  );
}
