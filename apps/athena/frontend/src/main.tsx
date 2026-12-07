import portrait from "./assets/portrait.webp";
import { lazy, Suspense, useState } from "react";
import type { FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  Console,
  Dashboard,
  Facts,
  Field,
  Jobs,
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
import type { PageProps, Row } from "../../../../packages/ui/console";
const Graph = lazy(() => import("./graph").then((module) => ({ default: module.Graph })));
import { ClaimInspector, DocumentFacts, ReferenceView, statuses } from "./inspector";

function Imports() {
  const { request, role } = useSession();
  const list = useQuery<Row[]>("/imports", 4000);
  const action = useAction();
  function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget,
      body = new FormData(form);
    void action.run(async () => {
      await request("/imports", { method: "POST", body });
      form.reset();
      list.refresh();
    }, "Pachetul a intrat în coada de validare.");
  }
  return (
    <>
      {role !== "cititor" && (
        <Section title="Încarcă un pachet semnat">
          <form onSubmit={upload}>
            <Field title="Arhivă ZIP">
              <input name="file" type="file" accept=".zip,application/zip" required />
            </Field>
            <button disabled={action.busy}>{action.busy ? "Se încarcă…" : "Trimite la validare"}</button>
            {action.notice}
          </form>
        </Section>
      )}
      <Section title="Istoric importuri">
        <Result result={list} empty="Niciun pachet încărcat.">
          <Table
            rows={list.data ?? []}
            cols={["Import", "Pachet", "Producător", "Creat", "Stare", "Detalii"]}
            render={(r) => [
              r.id,
              r.package_id,
              r.producer_id,
              when(r.created_at),
              <Pill value={r.state} />,
              r.detail,
            ]}
          />
        </Result>
      </Section>
    </>
  );
}
function Documents() {
  const { request, role } = useSession();
  const list = useQuery<Row[]>("/documents", 6000);
  const [id, setId] = useState("");
  const doc = useQuery<Row>(id ? "/documents/" + idPath(id) : null, 6000);
  const action = useAction();
  return (
    <>
      {id && (
        <Section title="Document importat" action={<NavLink onClick={() => setId("")}>Închide</NavLink>}>
          <Result result={doc}>
            {doc.data && (
              <>
                <h3>{doc.data.title}</h3>
                <DocumentFacts doc={doc.data} />
                <Facts
                  entries={[
                    ["Analiză", <Pill value={doc.data.analysis_state} />],
                    ...statuses.map(
                      (s) => [tr(s), doc.data?.assessment_counts?.[s] ?? 0] as [string, number],
                    ),
                  ]}
                />
                {role !== "cititor" && (
                  <button
                    disabled={action.busy}
                    onClick={() =>
                      void action.run(async () => {
                        await request("/documents/" + idPath(id) + "/analyze", jsonPost());
                        doc.refresh();
                      }, "Rularea a fost programată.")
                    }
                  >
                    Programează analiză
                  </button>
                )}
                {action.notice}
                <details>
                  <summary>Rulări de analiză</summary>
                  <Table
                    rows={doc.data.runs ?? []}
                    cols={["Rulare", "Stare", "Început", "Final", "Configurație"]}
                    render={(r) => [
                      r.id,
                      <Pill value={r.state} />,
                      when(r.started_at),
                      when(r.finished_at),
                      r.metadata && (
                        <details>
                          <summary>Metadate</summary>
                          <pre className="text">
                            {typeof r.metadata === "string"
                              ? r.metadata
                              : JSON.stringify(r.metadata, null, 2)}
                          </pre>
                        </details>
                      ),
                    ]}
                  />
                </details>
                <h3>Text integral</h3>
                <p className="text">{doc.data.text}</p>
              </>
            )}
          </Result>
        </Section>
      )}
      <Section title="Versiuni publicate">
        <Result result={list} empty="Niciun document publicat.">
          <Table
            rows={list.data ?? []}
            cols={["Document", "Set de date", "Colectare", "Versiune", "Analiză"]}
            render={(r) => [
              <NavLink onClick={() => setId(r.id)}>{r.title ?? r.id}</NavLink>,
              datasetLabel(r.dataset),
              when(r.collected_at),
              r.version_rank === 1 ? "Curentă" : "Istoric",
              <Pill value={r.analysis_state} />,
            ]}
          />
        </Result>
      </Section>
    </>
  );
}
function References() {
  const list = useQuery<Row[]>("/references", 10000);
  const { request, role } = useSession();
  const action = useAction();
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const file = f.get("record") as File;
    void action.run(async () => {
      if (file.size > 65536) throw Error("Fișierul depășește 64 KiB.");
      let input;
      try {
        input = JSON.parse(await file.text());
      } catch {
        throw Error("Fișier JSON invalid.");
      }
      if (!input || Array.isArray(input) || typeof input !== "object")
        throw Error("Se așteaptă o singură înregistrare JSON.");
      await request("/references", jsonPost(input));
      form.reset();
      list.refresh();
    }, "Versiunea referinței a fost înregistrată.");
  }
  return (
    <>
      <Section title="Registrul de referințe">
        <Result result={list} empty="Nicio referință disponibilă.">
          {list.data?.map((r) => (
            <ReferenceView key={r.id} record={r} />
          ))}
        </Result>
      </Section>
      {role !== "cititor" && (
        <Section title="Adaugă o referință versionată">
          <form onSubmit={submit}>
            <Field title="Înregistrare JSON cu origine și justificare">
              <input type="file" accept=".json,application/json" name="record" required />
            </Field>
            <button disabled={action.busy}>Înregistrează referința</button>
            {action.notice}
          </form>
        </Section>
      )}
    </>
  );
}
function Reviews() {
  const result = useQuery<Row[]>("/reviews", 7000);
  const [id, setId] = useState("");
  return (
    <>
      <Section title="Afirmații în așteptare">
        <Result result={result} empty="Nicio afirmație în coada de revizuire.">
          <Table
            rows={result.data ?? []}
            cols={["Subiect", "Predicat", "Fragment", "Stare"]}
            render={(r) => [
              <NavLink onClick={() => setId(r.claim_id)}>{r.subject ?? r.claim_id}</NavLink>,
              tr(r.predicate),
              r.quote,
              <Pill value={r.review_state} />,
            ]}
          />
        </Result>
      </Section>
      {id && <ClaimInspector key={id} id={id} onReview={result.refresh} />}
    </>
  );
}
function Model() {
  const model = useQuery<Row>("/ai/status", 15000);
  const r = model.data ?? {};
  return (
    <Section title="Inferență locală" action={<NavLink onClick={model.refresh}>Actualizează</NavLink>}>
      <Result result={model}>
        <Facts
          entries={[
            ["Model", r.model],
            ["Stare", <Pill value={r.status} />],
            ["Digest", r.digest],
            ["Cuantizare", r.quantization],
            ["Runtime", r.runtime],
            ["Prompt", r.prompt_version],
            ["Schemă", r.schema_version],
          ]}
        />
        {r.status === "model_unavailable" && (
          <p className="notice">
            Modelul nu este disponibil pentru analiză. Documentele importate pot fi consultate.
          </p>
        )}
      </Result>
    </Section>
  );
}
const nav: [string, string][] = [
  ["dashboard", "Tablou de bord"],
  ["imports", "Importuri"],
  ["documents", "Documente"],
  ["graph", "Graf de entități"],
  ["references", "Referințe"],
  ["reviews", "Revizuire"],
  ["model", "Stare AI"],
  ["jobs", "Joburi"],
];
function page({ page, navigate }: PageProps) {
  switch (page) {
    case "imports":
      return <Imports />;
    case "documents":
      return <Documents />;
    case "references":
      return <References />;
    case "reviews":
      return <Reviews />;
    case "graph":
      return (
        <Suspense fallback={<p role="status">Se încarcă graful…</p>}>
          <Graph />
        </Suspense>
      );
    case "model":
      return <Model />;
    case "jobs":
      return (
        <Section title="Operațiuni înregistrate">
          <Jobs />
        </Section>
      );
    default:
      return (
        <Dashboard
          navigate={navigate}
          metrics={{
            documents: ["Documente", "documents"],
            imports: ["Importuri", "imports"],
            entities: ["Entități", "graph"],
            claims: ["Afirmații", "reviews"],
            jobs: ["Joburi", "jobs"],
          }}
        />
      );
  }
}
createRoot(document.getElementById("root")!).render(
  <Console portrait={portrait} brand="Athena" subtitle="Analiză și dovezi" nav={nav} render={page} />,
);
