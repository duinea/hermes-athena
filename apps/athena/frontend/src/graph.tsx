import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import cytoscape from "cytoscape";
import {
  Facts,
  Field,
  NavLink,
  Pill,
  Result,
  Section,
  Table,
  datasetLabel,
  idPath,
  jsonPost,
  tr,
  useAction,
  useQuery,
  useSession,
  when,
} from "../../../../packages/ui/console";
import type { Row } from "../../../../packages/ui/console";
import { ClaimInspector, predicates, statuses, types } from "./inspector";

type GraphData = { nodes: Row[]; edges: Row[]; truncated: boolean };
const emptyGraph: GraphData = { nodes: [], edges: [], truncated: false };
function edgeCaption(r: Row) {
  return [
    tr(r.predicate),
    r.negated ? "negată" : null,
    r.modality && r.modality !== "realized" ? tr(r.modality) : null,
    r.attribution ? "atribuită · " + r.attribution : null,
    r.review_state === "NEEDS_REVIEW" ? "de revizuit" : null,
  ]
    .filter(Boolean)
    .join(" · ");
}
function Drawing({
  graph,
  onNode,
  onEdge,
}: {
  graph: GraphData;
  onNode: (id: string) => void;
  onEdge: (id: string) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const handlers = useRef({ onNode, onEdge });
  handlers.current = { onNode, onEdge };
  useEffect(() => {
    if (!box.current) return;
    const cy = cytoscape({
      container: box.current,
      elements: [
        ...graph.nodes.map((r) => ({ data: { id: r.id, label: r.label, type: r.type } })),
        ...graph.edges.map((r) => ({
          data: { id: r.id, source: r.source, target: r.target, label: edgeCaption(r), status: r.status },
        })),
      ],
      minZoom: 0.2,
      maxZoom: 3,
      style: [
        {
          selector: "node",
          style: {
            "background-color": "#273e47",
            color: "#20343d",
            label: "data(label)",
            "font-size": 13,
            "text-valign": "bottom",
            "text-margin-y": 5,
            "text-wrap": "wrap",
            "text-max-width": "125px",
            width: 36,
            height: 36,
          },
        },
        { selector: 'node[type="PERSON"]', style: { "background-color": "#206d79" } },
        {
          selector: 'node[type="CONTRACT"],node[type="PROJECT"]',
          style: { "background-color": "#99742b", shape: "round-rectangle" },
        },
        {
          selector: "edge",
          style: {
            width: 2,
            "curve-style": "bezier",
            "line-color": "#8d9da2",
            "target-arrow-shape": "triangle",
            "target-arrow-color": "#8d9da2",
            label: "data(label)",
            "font-size": 10,
            "text-background-color": "#ffffff",
            "text-background-opacity": 1,
            "text-wrap": "wrap",
            "text-max-width": "100px",
          },
        },
        {
          selector: 'edge[status="REFUTED"], edge[status="CONFLICTING"]',
          style: { "line-color": "#a74831", "target-arrow-color": "#a74831", "line-style": "dashed" },
        },
        {
          selector: ":selected",
          style: {
            "border-width": 3,
            "border-color": "#bc8620",
            "line-color": "#bc8620",
            "target-arrow-color": "#bc8620",
          },
        },
      ],
      layout: { name: "circle", padding: 35, avoidOverlap: true },
    });
    cy.on("tap", "node", (e) => handlers.current.onNode(e.target.id()));
    cy.on("tap", "edge", (e) => handlers.current.onEdge(e.target.id()));
    const resize = new ResizeObserver(() => {
      cy.resize();
      cy.fit(undefined, 32);
    });
    resize.observe(box.current);
    return () => {
      resize.disconnect();
      cy.destroy();
    };
  }, [graph]);
  return (
    <div
      ref={box}
      className="graph"
      role="img"
      aria-label="Graf interactiv al afirmațiilor. Nodurile și muchiile sunt disponibile și în listele de mai jos."
    />
  );
}
function EntityDetail({ id, expand }: { id: string; expand: (id: string) => void }) {
  const record = useQuery<Row>("/entities/" + idPath(id));
  const { request, role } = useSession();
  const action = useAction();
  const r = record.data ?? {};
  function match(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    void action.run(async () => {
      await request(
        "/entities/" + idPath(id) + "/match",
        jsonPost({ reference_id: f.get("reference_id") || null, reason: f.get("reason") }),
      );
      record.refresh();
    }, "Decizia de identitate a fost salvată.");
  }
  return (
    <Section title="Detalii entitate">
      <Result result={record}>
        <h3>{r.label}</h3>
        <Facts
          entries={[
            ["Tip", tr(r.type)],
            ["Set de date", datasetLabel(r.dataset)],
            ["Aliasuri", r.aliases?.join(", ") || "—"],
            [
              "Identificatori",
              Array.isArray(r.identifiers)
                ? r.identifiers.join(", ")
                : Object.entries(r.identifiers ?? {})
                    .map(([k, v]) => k + " · " + v)
                    .join(", "),
            ],
            ["ID entitate", r.id],
          ]}
        />
        <button onClick={() => expand(id)}>Extinde un nivel</button>
        {role !== "cititor" && (
          <details>
            <summary>Corelare manuală</summary>
            <form onSubmit={match}>
              <Field title="Referință">
                <select name="reference_id">
                  <option value="">Revocă potrivirea</option>
                  {(r.candidates ?? []).map((v: Row) => (
                    <option key={v.id} value={v.id}>
                      {v.subject_name} · {v.subject_key} · v{v.snapshot}
                    </option>
                  ))}
                </select>
              </Field>
              <Field title="Motiv">
                <textarea name="reason" minLength={3} maxLength={900} required />
              </Field>
              <button disabled={action.busy}>Salvează potrivirea</button>
            </form>
            {action.notice}
          </details>
        )}
        {r.match_history?.length > 0 && (
          <details>
            <summary>Istoric de corelare</summary>
            <Table
              rows={r.match_history}
              cols={["Moment", "Autor", "Referință", "Motiv"]}
              render={(v) => [when(v.created_at), v.actor, v.reference_id ?? "Revocată", v.reason]}
            />
          </details>
        )}
      </Result>
    </Section>
  );
}
const choices = (values: string[]) =>
  values.map((v) => (
    <option key={v} value={v}>
      {tr(v)}
    </option>
  ));
export function Graph() {
  const [query, setQuery] = useState<string | null>(null);
  const entities = useQuery<Row[]>(query === null ? null : "/entities?q=" + encodeURIComponent(query));
  const [focus, setFocus] = useState("");
  const [selection, setSelection] = useState<{ type: "node" | "edge"; id: string } | null>(null);
  const [filters, setFilters] = useState("limit=25");
  const [offset, setOffset] = useState(0);
  const [previous, setPrevious] = useState<GraphData>(emptyGraph);
  const result = useQuery<GraphData>(
    focus ? "/graph?entity_id=" + idPath(focus) + "&offset=" + offset + "&" + filters : null,
  );
  const [graph, setGraph] = useState<GraphData>(emptyGraph);
  const [cap, setCap] = useState(false);
  useEffect(() => {
    if (!result.data) {
      setGraph(previous);
      return;
    }
    const nodes = new Map(previous.nodes.map((r) => [r.id, r]));
    const edges = new Map(previous.edges.map((r) => [r.id, r]));
    const incoming = new Map(result.data.nodes.map((r) => [r.id, r]));
    const root = incoming.get(focus);
    if (root && nodes.size < 150) nodes.set(focus, root);
    let limited = false;
    for (const edge of result.data.edges) {
      const missing = [...new Set([edge.source, edge.target])].filter((id) => !nodes.has(id));
      if ((!edges.has(edge.id) && edges.size >= 150) || nodes.size + missing.length > 150) {
        limited = true;
        break;
      }
      for (const id of missing) {
        const node = incoming.get(id);
        if (node) nodes.set(id, node);
      }
      if (nodes.has(edge.source) && nodes.has(edge.target)) edges.set(edge.id, edge);
    }
    setCap(limited);
    setGraph({ nodes: [...nodes.values()], edges: [...edges.values()], truncated: result.data.truncated });
  }, [result.data, previous, focus]);
  function selectRoot(id: string) {
    setPrevious(emptyGraph);
    setFocus(id);
    setOffset(0);
    setSelection({ type: "node", id });
  }
  function filter(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const params = new URLSearchParams();
    for (const [key, value] of new FormData(e.currentTarget)) if (value) params.set(key, String(value));
    setPrevious(emptyGraph);
    setOffset(0);
    setSelection(focus ? { type: "node", id: focus } : null);
    setFilters(params.toString());
  }
  const node = (id: string) => setSelection({ type: "node", id });
  const edge = (id: string) => setSelection({ type: "edge", id });
  const names = new Map(graph.nodes.map((n) => [n.id, n.label]));
  const limit = Number(new URLSearchParams(filters).get("limit") ?? 25);
  return (
    <>
      <Section title="Caută o entitate">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setQuery(String(new FormData(e.currentTarget).get("q") ?? "").trim());
            entities.refresh();
          }}
        >
          <div className="fields">
            <Field title="Nume sau alias">
              <input name="q" maxLength={200} required />
            </Field>
            <button>Caută</button>
          </div>
        </form>
        {query !== null && (
          <Result result={entities} empty="Nicio entitate găsită.">
            <div className="results">
              {entities.data?.map((r) => (
                <button key={r.id} onClick={() => selectRoot(r.id)}>
                  {r.label} · {tr(r.type)} · {datasetLabel(r.dataset)}
                </button>
              ))}
            </div>
          </Result>
        )}
      </Section>
      {focus && (
        <>
          <Section title="Vecinătatea entității">
            <details>
              <summary>Filtre și limita paginii</summary>
              <form onSubmit={filter}>
                <div className="fields">
                  <Field title="Tip entitate">
                    <select name="entity_type">
                      <option value="">Toate</option>
                      {choices(types)}
                    </select>
                  </Field>
                  <Field title="Relație">
                    <select name="predicate">
                      <option value="">Toate</option>
                      {choices(predicates)}
                    </select>
                  </Field>
                  <Field title="Evaluare">
                    <select name="status">
                      <option value="">Toate</option>
                      {choices(statuses)}
                    </select>
                  </Field>
                  <Field title="Proveniență (ID sursă, producător sau dataset)">
                    <input name="provenance" maxLength={200} />
                  </Field>
                  <Field title="Evenimente de la">
                    <input type="date" name="from_date" />
                  </Field>
                  <Field title="Până la">
                    <input type="date" name="to_date" />
                  </Field>
                  <Field title="Muchii pe pagină">
                    <input type="number" min={1} max={100} name="limit" defaultValue={25} required />
                  </Field>
                </div>
                <button>Aplică filtrele</button>
              </form>
            </details>
            <Result result={result}>
              <p className="meta">
                Noduri afișate: {graph.nodes.length} · Afirmații afișate: {graph.edges.length}
              </p>
              <Drawing graph={graph} onNode={node} onEdge={edge} />
              {cap && (
                <p className="notice">
                  Limita locală de 150 de noduri sau muchii a fost atinsă. Restrânge filtrele.
                </p>
              )}
              {result.data?.truncated && (
                <div className="buttons">
                  <span className="meta">Mai există relații pentru entitatea curentă.</span>
                  <button
                    className="secondary"
                    disabled={cap}
                    onClick={() => {
                      setPrevious(graph);
                      setOffset(offset + limit);
                    }}
                  >
                    Încarcă pagina următoare
                  </button>
                </div>
              )}
              <details>
                <summary>Noduri și afirmații</summary>
                <div className="results">
                  {graph.nodes.map((r) => (
                    <button key={r.id} onClick={() => node(r.id)}>
                      {r.label}
                    </button>
                  ))}
                </div>
                <Table
                  cols={["Subiect", "Relație", "Obiect", "Evaluare"]}
                  rows={graph.edges}
                  render={(r) => [
                    names.get(r.source),
                    <NavLink onClick={() => edge(r.id)}>{edgeCaption(r)}</NavLink>,
                    names.get(r.target),
                    <Pill value={r.status} />,
                  ]}
                />
              </details>
            </Result>
          </Section>
          {selection?.type === "node" && !selection.id.startsWith("value:") && (
            <EntityDetail
              key={selection.id}
              id={selection.id}
              expand={(id) => {
                setPrevious(graph);
                setFocus(id);
                setOffset(0);
                result.refresh();
              }}
            />
          )}
          {selection?.type === "node" && selection.id.startsWith("value:") && (
            <Section title="Valoarea afirmației">
              <p>{names.get(selection.id)}</p>
              <NavLink onClick={() => edge(selection.id.slice(6))}>Inspectează afirmația</NavLink>
            </Section>
          )}
          {selection?.type === "edge" && (
            <ClaimInspector
              key={selection.id}
              id={selection.id}
              onReview={() => {
                setPrevious(emptyGraph);
                result.refresh();
              }}
            />
          )}
        </>
      )}
    </>
  );
}
