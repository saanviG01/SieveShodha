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
        await api.post("/documents", data, {
          signal: c.signal,
          onUploadProgress: (e) =>
            patch({ progress: Math.round((e.progress || 0) * 100) }),
        });
        patch({ done: true, progress: 100, message: "Uploaded" });
        toast.success(row.file.name + " uploaded");
      } catch (err) {
        const message = c.signal.aborted ? "Upload cancelled" : error(err);
        patch({ message });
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
              {(busy || r.message) && <progress max={100} value={r.progress} />}
            </div>
          ))}
        </section>
        <section className="card stack">
          <h2>Document information</h2>
          <p>Optional fields apply to all selected files.</p>
          <Metadata />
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
          detail={"Permanently delete " + d.filename + " and its reviews?"}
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
    sources = useData("/sources");
  const result = useData("/documents?" + f.query),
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
                <Actions d={d} />
              </article>
            ))}
          </div>
        ) : (
          <div className="scroll">
            <table>
              <thead>
                <tr>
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
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((d) => (
                  <tr key={d.id}>
                    <td>{title(d)}</td>
                    <td>{d.kind.toUpperCase()}</td>
                    <td>{d.category}</td>
                    <td>{bytes(d.size)}</td>
                    <td>{d.uploader}</td>
                    <td>{date(d.created)}</td>
                    <td>
                      <Badge>{d.status}</Badge>
                    </td>
                    <td>
                      <Actions d={d} />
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
export function Details() {
  const { id } = useParams(),
    path = "/documents/" + id,
    result = useData(path),
    d = result.data,
    { u } = useApp();
  if (!d) return <Busy query={result} />;
  return (
    <>
      <Head title={d.title} sub={d.filename}>
        <Actions d={d} detail />
      </Head>
      <div className="two">
        <section className="card">
          <h2>Document details</h2>
          {Object.entries({
            "File type": d.kind.toUpperCase(),
            Size: bytes(d.size),
            Category: d.category,
            Description: d.description,
            Source: d.source_name,
            Tags: d.tags,
            "Uploaded by": d.uploader,
            "Upload date": date(d.created, true),
            "Document ID": id,
            "Manual review": <Badge>{d.status}</Badge>,
            "Scan status": <Badge>{d.scan}</Badge>,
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
            Approval is a manual decision. It does not indicate a security scan.
          </p>
          {u.admin && (
            <form
              key={d.updated}
              className="stack"
              onSubmit={(e) => {
                e.preventDefault();
                const body = Object.fromEntries(new FormData(e.currentTarget));
                run(() => api.post(path + "/review", body), "Review recorded");
              }}
            >
              <Select
                label="Review decision"
                values={states}
                name="status"
                defaultValue={d.status}
              />
              <label>
                Comments
                <textarea name="comments" />
              </label>
              <Button>Record review</Button>
            </form>
          )}
          {d.reviews.map((r) => (
            <div className="line" key={r.id}>
              {r.by} · {r.status}
              <small>{date(r.created, true)}</small>
              {r.comments}
            </div>
          ))}
          <h2>Activity history</h2>
          {d.history.map((r) => (
            <div key={r.id}>
              {r.action}
              <small>
                {r.by} · {date(r.created, true)}
              </small>
            </div>
          ))}
        </section>
      </div>
      <section className="card">
        {[
          "Extracted Content",
          "Security Findings",
          "Risk Assessment",
          "Memory Dependencies",
          "Source Verification",
        ].map((v) => (
          <div className="between line" key={v}>
            {v}
            <Badge>Unavailable in Phase 1</Badge>
          </div>
        ))}
      </section>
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
              <small>
                Created by {r.creator} · {date(r.created)}
              </small>
              {r.verifier && (
                <p>
                  {r.verified_by} · {date(r.verified_at)} — {r.notes}
                </p>
              )}
              <div className="between">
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
                const body = Object.fromEntries(new FormData(e.currentTarget));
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
