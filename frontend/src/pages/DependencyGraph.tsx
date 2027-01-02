import cytoscape from "cytoscape";
import { useRef, useEffect, useState } from "react";
import { Maximize, ZoomIn, ZoomOut, Focus } from "lucide-react";
import { Link } from "react-router-dom";
import { date } from "../shared";

export const words = (s: string) => s.toLowerCase().replaceAll("_", " ");
const shapes = {
  source:
    "M4 5C4 1 20 1 20 5S4 9 4 5V19C4 23 20 23 20 19V5 M4 12C4 16 20 16 20 12",
  document: "M5 3H14L19 8V21H5Z M14 3V8H19 M8 12H16 M8 16H14",
  version: "M5 5H16V17H5Z M9 21H20V9",
  memory:
    "M6 7H18V18H6Z M9 4V7M15 4V7M9 18V21M15 18V21M3 10H6M3 15H6M18 10H21M18 15H21",
  generation: "M2 8L12 3 22 8 12 13Z M2 12L12 17 22 12M2 16L12 21 22 16",
  response: "M3 4H21V17H10L4 21V17H3Z M7 9H17M7 13H14",
  retrieval: "M17 10A7 7 0 1 1 3 10A7 7 0 1 1 17 10 M15 15L21 21",
  finding: "M12 2L21 6V11Q21 17 12 22Q3 17 3 11V6Z M12 8V12M12 16V16.1",
};
const icon = (type) =>
  "data:image/svg+xml;charset=utf-8," +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24"><path d="' +
      (shapes[type] || "M5 6H19M5 12H19M5 18H14") +
      '" stroke="white" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7"/></svg>',
  );
const colors = {
  source: "#2563eb",
  document: "#4f46e5",
  version: "#64748b",
  chunk: "#0891b2",
  generation: "#9333ea",
  response: "#7c3aed",
  retrieval: "#b45309",
  finding: "#be123c",
  scan: "#be123c",
  decision: "#be123c",
};
export function Canvas({ g, path, select, selected }) {
  const ref = useRef<HTMLDivElement>(null),
    cy = useRef<cytoscape.Core | null>(null);
  const [layout, set] = useState("breadthfirst");
  useEffect(() => {
    const label = getComputedStyle(document.documentElement)
      .getPropertyValue("--text")
      .trim();
    const graph = cytoscape({
      container: ref.current!,
      minZoom: 0.05,
      maxZoom: 4,
      wheelSensitivity: 0.25,
      elements: [
        ...g.nodes.map((n) => ({
          data: {
            id: n.key,
            icon: icon(n.type),
            title:
              n.type +
              " · " +
              n.key.split(":")[1].slice(0, 5) +
              "\n" +
              n.label.slice(0, 20),
            color: colors[n.type] || "#087e74",
          },
        })),
        ...g.edges.map((e) => ({
          data: {
            ...e,
            arrow: e.directed ? "triangle" : "none",
            line: !e.directed ? "dashed" : e.historical ? "dotted" : "solid",
            color:
              e.relation === "CITED_BY"
                ? "#059669"
                : e.relation.match(/SCAN|FINDING|EVALUATED/)
                  ? "#e07846"
                  : "#8498b1",
          },
        })),
      ],
      style: [
        {
          selector: "node",
          style: {
            label: "data(title)",
            color: label,
            "background-color": "data(color)",
            width: 38,
            height: 38,
            "background-image": "data(icon)",
            "text-background-color": getComputedStyle(document.documentElement)
              .getPropertyValue("--paper")
              .trim(),
            "text-background-opacity": 0.96,
            "text-background-padding": 3,
            "text-background-shape": "roundrectangle",
            "font-weight": 550,
            "font-size": 11,
            "text-wrap": "wrap",
            "text-margin-y": -7,
          },
        },
        {
          selector: "edge",
          style: {
            "curve-style": "bezier",
            "line-color": "data(color)",
            "line-style": "data(line)",
            "target-arrow-color": "data(color)",
            "target-arrow-shape": "data(arrow)",
            width: 2,
          },
        },
        {
          selector: ".chosen",
          style: {
            "border-width": 4,
            "border-color": "#d89a26",
            "line-color": "#d89a26",
            "target-arrow-color": "#d89a26",
            "z-index": 9,
          },
        },
        { selector: "edge.chosen", style: { width: 5 } },
        { selector: ".dim", style: { opacity: 0.2 } },
      ] as any,
      layout: {
        name: layout,
        animate: false,
        padding: 36,
        spacingFactor: 1.35,
        avoidOverlap: true,
        nodeDimensionsIncludeLabels: true,
        roots: layout === "breadthfirst" ? [g.nodes[0].key] : undefined,
      } as any,
    });
    cy.current = graph;
    const observer = new MutationObserver(() =>
      graph
        .nodes()
        .style({
          color: getComputedStyle(document.documentElement)
            .getPropertyValue("--text")
            .trim(),
          "text-background-color": getComputedStyle(document.documentElement)
            .getPropertyValue("--paper")
            .trim(),
        }),
    );
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class"],
    });
    graph.on("tap", "node,edge", (e) => select(e.target.id()));
    const obs = new ResizeObserver(() => {
      graph.resize();
      graph.fit(undefined, 36);
    });
    obs.observe(ref.current!);
    return () => {
      observer.disconnect();
      obs.disconnect();
      graph.destroy();
    };
  }, [g, layout]);
  useEffect(() => {
    const graph = cy.current!;
    graph.elements().removeClass("chosen dim");
    if (path) {
      graph.elements().addClass("dim");
      for (const id of [...path.nodes, ...path.edges])
        graph.getElementById(id).removeClass("dim").addClass("chosen");
    }
    if (selected)
      graph.getElementById(selected).removeClass("dim").addClass("chosen");
  }, [g, path, selected, layout]);
  const zoom = (scale) => {
    const c = cy.current!;
    c.zoom({
      level: c.zoom() * scale,
      renderedPosition: { x: c.width() / 2, y: c.height() / 2 },
    });
  };
  return (
    <section className="card dg">
      <div className="tools">
        <select
          aria-label="Graph layout"
          value={layout}
          onChange={(e) => set(e.target.value)}
        >
          {["breadthfirst", "circle", "grid", "cose"].map((k, i) => (
            <option key={k} value={k}>
              {["Hierarchy", "Circle", "Grid", "Force directed"][i]}
            </option>
          ))}
        </select>
        <button aria-label="Zoom in" onClick={() => zoom(1.25)}>
          <ZoomIn />
        </button>
        <button aria-label="Zoom out" onClick={() => zoom(0.8)}>
          <ZoomOut />
        </button>
        <button
          aria-label="Fit graph"
          onClick={() => cy.current?.fit(undefined, 36)}
        >
          <Focus />
        </button>
        <button
          aria-label="Fullscreen"
          onClick={() =>
            document.fullscreenElement
              ? document.exitFullscreen()
              : ref.current?.parentElement?.requestFullscreen()
          }
        >
          <Maximize />
        </button>
      </div>
      <div aria-label="Dependency graph" ref={ref} className="dg-map" />
      <small>
        → Recorded link　 ⋯ Historical　 – – Association　{" "}
        <b style={{ color: "#059669" }}>Citation</b>　{" "}
        <b style={{ color: "#d97736" }}>Security</b>
      </small>
    </section>
  );
}

export function Inspector({ g, id, focus, select, href }) {
  const n = g.nodes.find((n) => n.key === id),
    e = g.edges.find((e) => e.id === id),
    x = n || e || g.nodes[0];
  const incident = g.edges.filter(
    (e) => e.source === x.key || e.target === x.key,
  );
  return (
    <section className="stack card dg-info">
      <small>
        {e ? "RELATIONSHIP" : x.type.toUpperCase()} ·{" "}
        {x.historical ? "Historical" : "Recorded"}
      </small>
      <h2>{e ? words(x.relation) : x.label}</h2>
      {e ? (
        <>
          <p>
            {x.evidence} ·{" "}
            {x.directed
              ? "From origin to downstream record"
              : "Unordered association"}
          </p>
          {[x.source, x.target].map((k) => (
            <button key={k} className="link" onClick={() => select(k)}>
              {k}
            </button>
          ))}
          <p>
            {{
              GENERATED_MEMORY: "The segment references this source chunk.",
              EMBEDDED_AS:
                "The embedding generation records this segment as its input.",
              SNAPSHOT_SOURCE:
                "The version snapshot records this knowledge source.",
              SOURCE_OF:
                "This is the current document binding. Check the version snapshot for historical attribution.",
              RETURNED_IN:
                "A ranked retrieval result references this exact generation.",
              RETRIEVED_FOR_RESPONSE:
                "The response manifest records this candidate. Retrieval alone cannot establish delivery.",
              SELECTED_FOR_CONTEXT:
                "The candidate was considered for a context slot. It could still exceed the budget.",
              CONTEXT_REFERENCE:
                "The passage received a context slot during preparation.",
              PROVIDED_TO_MODEL:
                "The application recorded model processing. This does not prove influence.",
              CITED_BY:
                "A validated quotation was published against this context reference.",
              SIMILAR: "Cosine similarity is a candidate association only.",
              LOCATION_OVERLAP:
                "The scanner offsets intersect this chunk within the same extraction.",
            }[x.relation] ||
              (x.directed
                ? "This link follows the indicated database record."
                : "Association only. No derivation is implied.")}
          </p>
          <small>{x.reference}</small>
        </>
      ) : (
        <>
          <p>{x.status}</p>
          <small>{x.key}</small>
        </>
      )}
      <small>{date(x.created, true)}</small>
      <dl>
        {Object.entries(x.metadata).map(
          ([k, v]) =>
            v != null && (
              <div key={k}>
                <dt>{words(k)}</dt>
                <dd>{String(v)}</dd>
              </div>
            ),
        )}
      </dl>
      {!e && (
        <>
          {x.url && <Link to={x.url}>Open resource ↗</Link>}
          <button className="link" onClick={() => focus(x.key)}>
            Expand from here
          </button>
          {["lineage", "impact", "path-finder", "timeline"].map((p, i) => (
            <Link key={p} to={href(p, x.key)}>
              {
                [
                  "Trace origin",
                  "Analyze impact",
                  "Find path",
                  "View timeline",
                ][i]
              }
            </Link>
          ))}
          <h3>Visible links · {incident.length}</h3>
          {incident.map((r) => (
            <button className="link" key={r.id} onClick={() => select(r.id)}>
              {r.directed ? (r.source === x.key ? "→ " : "← ") : "↔ "}
              {words(r.relation)}
            </button>
          ))}
        </>
      )}
    </section>
  );
}
