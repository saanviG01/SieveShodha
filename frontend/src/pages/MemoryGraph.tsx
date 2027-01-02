import cytoscape from "cytoscape";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useData, Busy, Empty, Button, api, run } from "../shared";

function ComparePair({ left, right, score }: any) {
  const a = useData("/memories/" + left),
    b = useData("/memories/" + right);
  if (!a.data || !b.data) return <Busy query={a.isError ? a : b} />;
  return (
    <section className="card stack">
      <div className="between">
        <h2>Review passages</h2>
        <span className="memScore">
          Cosine similarity {score.cosine.toFixed(4)}
        </span>
      </div>
      <div className="two">
        {[a.data, b.data].map((m) => (
          <div key={m.id}>
            <Link to={"/memories/" + m.id}>
              {m.provenance.title} · {m.position}.{m.segment + 1}
            </Link>
            <p className="whitespace-pre-wrap mt-2">{m.body}</p>
          </div>
        ))}
      </div>
      <p>
        Confirming links both passages. Dismissing hides this suggestion.
        Neither action changes the text or its approval.
      </p>
      <div className="tools">
        {["Confirmed", "Dismissed"].map((d) => (
          <Button
            key={d}
            variant={d === "Confirmed" ? "default" : "outline"}
            disabled={score.relation === d + " relationship"}
            onClick={() =>
              run(
                () =>
                  api.post(
                    "/memories/" +
                      left +
                      "/relationships/" +
                      right +
                      "?decision=" +
                      d,
                  ),
                "Relationship " + d.toLowerCase(),
              )
            }
          >
            {d === "Confirmed" ? "Confirm relationship" : "Dismiss suggestion"}
          </Button>
        ))}
      </div>
    </section>
  );
}
function Locator() {
  const [text, search] = useState(""),
    go = useNavigate();
  const q = useData(
    "/memories?q=" + encodeURIComponent(text.trim()),
    !!text.trim(),
  );
  return (
    <div className="card stack">
      <label>
        Find a memory
        <input
          placeholder="Search by document title or passage"
          maxLength={120}
          value={text}
          onChange={(e) => search(e.target.value)}
        />
      </label>
      {text.trim() &&
        (!q.data ? (
          <Busy query={q} />
        ) : !q.data.items.length ? (
          <p>No matches</p>
        ) : (
          q.data.items.map((m) => (
            <button
              className="text-left link"
              key={m.id}
              onClick={() => {
                search("");
                go("/memory-explorer?key=" + m.id);
              }}
            >
              {m.provenance.title} · {m.position}.{m.segment + 1} ·{" "}
              {m.effective}
            </button>
          ))
        ))}
    </div>
  );
}
export default function MemoryGraph({ focus }) {
  const [labels, show] = useState(false),
    [size, limit] = useState(12);
  const zoom = (factor: number) => {
    const cy = canvas.current;
    if (cy)
      cy.zoom({
        level: cy.zoom() * factor,
        renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
      });
  };
  const [relation, set] = useState(""),
    [selected, pick] = useState<any>(),
    ref = useRef<HTMLDivElement>(null),
    canvas = useRef<cytoscape.Core | null>(null);
  const q = useData(
      "/memory-graph?relation=" +
        encodeURIComponent(relation) +
        "&size=" +
        size +
        (focus ? "&key=" + focus : ""),
    ),
    data = q.data;
  useEffect(() => {
    if (!ref.current || !data?.nodes.length) return;
    const cy = cytoscape({
      container: ref.current,
      elements: [
        ...data.nodes.map((n) => ({ data: n })),
        ...data.edges.map((e) => ({ data: e })),
      ],
      style: [
        {
          selector: "node",
          style: {
            "background-color": "#087e74",
            label: "data(label)",
            "text-wrap": "ellipsis",
            "text-max-width": "140px",
            "font-size": 12,
            color: "#17283e",
            "text-background-color": "#ffffff",
            "text-background-opacity": 0.95,
            "text-background-padding": "3px",
            "text-margin-y": -6,
          },
        },
        {
          selector: 'node[kind != "Memory"]',
          style: { "background-color": "#516ed4", shape: "round-rectangle" },
        },
        {
          selector: 'node[kind = "Memory"]',
          style: {
            label: (n: any) => n.data("label").split(" · ")[0],
            "text-valign": "center",
            "text-margin-y": 0,
            "text-background-opacity": 0,
            color: "white",
            width: 48,
            height: 48,
            "font-weight": "bold",
          },
        },
        {
          selector: "node:selected",
          style: { "border-width": 4, "border-color": "#e9ac45" },
        },
        {
          selector: "edge",
          style: {
            label: labels ? "data(label)" : "",
            "font-size": 10,
            "text-background-color": "white",
            "text-background-opacity": 0.94,
            "text-rotation": "autorotate",
            width: 2,
            "line-color": "#93acae",
            "curve-style": "bezier",
          },
        },
        {
          selector:
            'edge[label = "Similar"],edge[label = "Exact duplicate"],edge[label = "Dismissed relationship"]',
          style: { "line-style": "dashed", "line-color": "#d97706" },
        },
        {
          selector: 'edge[label = "Confirmed relationship"]',
          style: { "line-color": "#0d9488", width: 3 },
        },
      ],
      layout: {
        name: "concentric",
        concentric: (n) => (n.id() === data.nodes[0].id ? 10 : 1),
        minNodeSpacing: 132,
        padding: 38,
      },
      maxZoom: 2,
      minZoom: 0.08,
      wheelSensitivity: 0.25,
    });
    canvas.current = cy;
    cy.on("tap", "node", (e) => pick(e.target.data()));
    pick(data.nodes[0]);
    return () => {
      cy.destroy();
    };
  }, [data, labels]);
  if (!data) return <Busy query={q} />;
  if (!data.nodes.length)
    return <Empty>Generate memory to explore relationships.</Empty>;
  return (
    <div className="stack">
      <Locator />
      <div className="tools">
        <select
          aria-label="Relationship filter"
          value={relation}
          onChange={(e) => set(e.target.value)}
        >
          <option value="">All relationships</option>
          {[
            "Document",
            "Version",
            "Chunk",
            "Source",
            "Same chunk",
            "Same document",
            "Earlier or later version",
            "Exact duplicate",
            "Similar",
            "Confirmed relationship",
            "Dismissed relationship",
          ].map((k) => (
            <option key={k}>{k}</option>
          ))}
        </select>
        <Button variant="outline" onClick={() => zoom(1.25)}>
          Zoom in
        </Button>
        <Button variant="outline" onClick={() => zoom(0.8)}>
          Zoom out
        </Button>
        <Button variant="outline" onClick={() => show(!labels)}>
          {labels ? "Hide labels" : "Show labels"}
        </Button>
        <Button variant="outline" onClick={() => limit(size === 12 ? 50 : 12)}>
          {size === 12 ? "Expand connections" : "Collapse connections"}
        </Button>
        <Button
          variant="outline"
          onClick={() => canvas.current?.fit(undefined, 35)}
        >
          Fit graph
        </Button>
      </div>
      <section className="card">
        <div
          ref={ref}
          style={{ height: 460 }}
          aria-label="Memory relationships"
        />
        <p>
          Teal · Memory &nbsp; Blue · Provenance &nbsp; Dashed · Similarity
          suggestion
        </p>
      </section>
      {selected && (
        <div className="card tools">
          <b>{selected.kind}</b>
          <Link to={selected.link}>{selected.label}</Link>
          {selected.kind === "Memory" && (
            <>
              <Link to={"/memory-dependencies/graph?root=memory:"+selected.id+"&related=1"}>Explore dependencies</Link>
              <Link to={"/memory-explorer?key=" + selected.id}>
                Center here
              </Link>
              <Link to={"/response-history?memory=" + selected.id}>
                Response history
              </Link>
            </>
          )}
        </div>
      )}
      {selected && data.scores?.some((r) => r.id === selected.id) && (
        <ComparePair
          left={data.nodes[0].id}
          right={selected.id}
          score={data.scores.find((r) => r.id === selected.id)}
        />
      )}
      <div className="card stack">
        <h2>Connections</h2>
        {!data.edges.length && <p>No connections for this filter.</p>}
        {data.edges.map((e, i) => (
          <button
            className="between text-left"
            key={i}
            onClick={() => pick(data.nodes.find((n) => n.id === e.target))}
          >
            <span>
              {e.label}{" "}
              {data.scores.find((r) => r.id === e.target) &&
                " · Cosine similarity " +
                  data.scores.find((r) => r.id === e.target).cosine.toFixed(4)}
            </span>
            <b>{data.nodes.find((n) => n.id === e.target)?.label}</b>
          </button>
        ))}
      </div>
    </div>
  );
}
