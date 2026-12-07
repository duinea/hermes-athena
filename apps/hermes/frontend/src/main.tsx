import portrait from "./assets/portrait.webp";
import { useState } from "react";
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
  idPath,
  jsonPost,
  tr,
  useAction,
  useQuery,
  useSession,
  when,
} from "../../../../packages/ui/console";
import type { PageProps, Row } from "../../../../packages/ui/console";

function SourceEditor({ source, onSaved }: { source?: Row; onSaved: () => void }) {
  const { request } = useSession();
  const action = useAction();
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const input = {
      name: f.get("name"),
      domains: String(f.get("domains"))
        .toLowerCase()
        .split(/[,\s]+/)
        .filter(Boolean),
      rss_url: f.get("rss_url") || null,
      kind: f.get("kind"),
      interval_minutes: Number(f.get("interval")),
      active: f.has("active"),
    };
    void action.run(async () => {
      await request(
        source ? "/sources/" + idPath(source.id) : "/sources",
        jsonPost(input, source ? "PATCH" : "POST"),
      );
      onSaved();
    });
  }
  return (
    <form onSubmit={save}>
      {source?.site_url && <p>Site înscris · {source.site_url}</p>}
      <div className="fields">
        <Field title="Denumire">
          <input name="name" required maxLength={150} defaultValue={source?.name} />
        </Field>
        <Field title="Domenii permise (separate prin virgulă)">
          <input name="domains" required defaultValue={source?.domains.join(", ")} />
        </Field>
        <Field title="Tip">
          <select name="kind" defaultValue={source?.kind ?? "html"}>
            <option value="html">HTML</option>
            <option value="rss">RSS</option>
          </select>
        </Field>
        <Field title="URL flux RSS (opțional)">
          <input name="rss_url" type="url" defaultValue={source?.rss_url} />
        </Field>
        <Field title="Interval de colectare în minute">
          <input
            type="number"
            min="1"
            max="525600"
            name="interval"
            required
            defaultValue={source?.interval_minutes ?? 60}
          />
        </Field>
      </div>
      <label>
        <input name="active" type="checkbox" defaultChecked={source?.active ?? true} /> Sursă activă
      </label>
      {action.notice}
      <button disabled={action.busy}>Salvează sursa</button>
    </form>
  );
}
function SiteEditor({ onSaved }: { onSaved: () => void }) {
  const { request } = useSession();
  const action = useAction();
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const url = new FormData(e.currentTarget).get("url");
    void action.run(async () => {
      await request("/sources/site", jsonPost({ url }));
      onSaved();
    });
  }
  return (
    <form onSubmit={submit}>
      <Field title="Adresa site-ului">
        <input name="url" inputMode="url" placeholder="https://publicatie.ro" required maxLength={2048} />
      </Field>
      <p>Hermes caută un flux RSS sau Atom. Pe paginile HTML, Gemma selectează linkurile către articole. Colectarea se repetă la fiecare oră.</p>
      <button disabled={action.busy}>Configurează și colectează</button>
      {action.notice}
    </form>
  );
}

function Sources() {
  const list = useQuery<Row[]>("/sources", 7000);
  const { role } = useSession();
  const [edit, setEdit] = useState<Row | null | undefined>();
  const [manual, setManual] = useState(false);
  const [notice, setNotice] = useState("");
  function saved() {
    setEdit(undefined);
    list.refresh();
  }
  return (
    <>
      {notice && <p role="status">{notice}</p>}
      {edit !== undefined && (
        <Section
          title={edit ? "Editează sursa" : "Adaugă o sursă"}
          action={<NavLink onClick={() => setEdit(undefined)}>Închide</NavLink>}
        >
          {edit || manual ? (
            <SourceEditor key={edit?.id ?? "new"} source={edit ?? undefined} onSaved={saved} />
          ) : (
            <SiteEditor onSaved={() => {
              setNotice("Site înregistrat. Urmărește colectarea în Joburi și articolele extrase în Articole.");
              saved();
            }} />
          )}
          {!edit && <NavLink onClick={() => setManual(!manual)}>
            {manual ? "Configurare din link" : "Configurare manuală"}
          </NavLink>}
        </Section>
      )}
      <Section
        title="Registrul surselor"
        action={role === "admin" && <button onClick={() => { setManual(false); setNotice(""); setEdit(null); }}>Adaugă sursă</button>}
      >
        <Result result={list} empty="Nicio sursă configurată.">
          <Table
            cols={["Sursă", "Domenii", "Colectare periodică", "Stare", "Ultimul rezultat", ""]}
            rows={list.data ?? []}
            render={(r) => [
              r.name,
              r.domains.join(", "),
              r.rss_url || r.site_url ? (r.rss_url ? "RSS" : "Site") + " · " + r.interval_minutes + " min" : "—",
              r.active ? "Activă" : "Inactivă",
              tr(r.last_result),
              role === "admin" && <NavLink onClick={() => setEdit(r)}>Editează</NavLink>,
            ]}
          />
        </Result>
      </Section>
    </>
  );
}
function Collection() {
  const list = useQuery<Row[]>("/sources");
  const { role, request } = useSession();
  const action = useAction();
  const sources = list.data?.filter((s) => s.active) ?? [];
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    void action.run(
      () => request("/collect", jsonPost(Object.fromEntries(f))),
      "Cererea de colectare a fost înregistrată. Starea apare în Joburi.",
    );
  }
  return (
    <Section title="Colectează un articol">
      <Result result={list} empty="Configurează o sursă activă în registrul surselor.">
        {!sources.length ? (
          <p>Activează o sursă pentru colectare.</p>
        ) : (
          <form onSubmit={submit}>
            <Field title="Sursă">
              <select name="source_id" required>
                {sources.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </Field>
            <Field title="URL articol">
              <input name="url" type="url" maxLength={2048} required />
            </Field>
            <button disabled={action.busy || role === "cititor"}>Programează colectarea</button>
            {action.notice}
          </form>
        )}
      </Result>
    </Section>
  );
}
function Articles() {
  const list = useQuery<Row[]>("/articles", 8000);
  const [id, setId] = useState("");
  const doc = useQuery<Row>(id ? "/articles/" + idPath(id) : null);
  const versions = (list.data ?? []).filter((r) => r.article_id === doc.data?.article_id);
  return (
    <>
      {id && (
        <Section title="Versiune articol" action={<NavLink onClick={() => setId("")}>Închide</NavLink>}>
          <Result result={doc}>
            {doc.data && (
              <>
                <h3>{doc.data.title}</h3>
                <Facts
                  entries={[
                    ["Versiune", doc.data.revision_id],
                    ["Articol", doc.data.article_id],
                    ["Sursă", doc.data.source_id],
                    ["URL original", doc.data.original_url],
                    ["URL canonic", doc.data.canonical_url],
                    ["Autor", doc.data.author],
                    ["Limbă", doc.data.language],
                    ["Publicare", when(doc.data.published_at)],
                    ["Modificare", when(doc.data.modified_at)],
                    ["Colectare", when(doc.data.collected_at)],
                    ["Parser", doc.data.parser_version],
                    ["SHA-256", doc.data.text_sha256],
                  ]}
                />
                {versions.length > 1 && (
                  <Field title="Versiuni înregistrate">
                    <select value={id} onChange={(e) => setId(e.target.value)}>
                      {versions.map((v) => (
                        <option key={v.id} value={v.id}>
                          {when(v.collected_at)} · {v.id.slice(0, 8)}
                        </option>
                      ))}
                    </select>
                  </Field>
                )}
                <p className="text">{doc.data.text}</p>
              </>
            )}
          </Result>
        </Section>
      )}
      <Section title="Versiuni recente">
        <Result result={list} empty="Niciun articol colectat.">
          <Table
            cols={["Titlu", "Sursă", "Colectat", "Articole cu text identic"]}
            rows={list.data ?? []}
            render={(r) => [
              <NavLink onClick={() => setId(r.id)}>{r.title ?? r.id}</NavLink>,
              r.source_name,
              when(r.collected_at),
              r.duplicate_count,
            ]}
          />
        </Result>
      </Section>
    </>
  );
}
function Exports() {
  const { role, request } = useSession();
  const list = useQuery<Row[]>("/exports", 4000);
  const action = useAction();
  async function download(id: string) {
    const blob = await (await request("/exports/" + idPath(id) + "/download")).blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = id + ".zip";
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 2000);
  }
  return (
    <Section
      title="Pachete semnate"
      action={
        role !== "cititor" && (
          <button
            disabled={action.busy}
            onClick={() =>
              void action.run(async () => {
                await request("/exports", jsonPost());
                list.refresh();
              }, "Exportul a fost programat.")
            }
          >
            Generează export
          </button>
        )
      }
    >
      {action.notice}
      <Result result={list} empty="Niciun export generat.">
        <Table
          rows={list.data ?? []}
          cols={["Pachet", "Creat", "Versiuni", "Stare", "Fișier"]}
          render={(r) => [
            r.id,
            when(r.created_at),
            r.revision_count,
            <Pill value={r.state} />,
            r.state === "ready" && (
              <NavLink onClick={() => void action.run(() => download(r.id))}>Descarcă ZIP</NavLink>
            ),
          ]}
        />
      </Result>
    </Section>
  );
}
const nav: [string, string][] = [
  ["dashboard", "Tablou de bord"],
  ["sources", "Surse"],
  ["collect", "Colectare"],
  ["articles", "Articole"],
  ["exports", "Exporturi"],
  ["jobs", "Joburi"],
];
function page({ page, navigate }: PageProps) {
  switch (page) {
    case "sources":
      return <Sources />;
    case "collect":
      return <Collection />;
    case "articles":
      return <Articles />;
    case "exports":
      return <Exports />;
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
            sources: ["Surse", "sources"],
            articles: ["Articole", "articles"],
            exports: ["Exporturi", "exports"],
            jobs: ["Joburi", "jobs"],
          }}
        />
      );
  }
}
createRoot(document.getElementById("root")!).render(
  <Console portrait={portrait} brand="Hermes" subtitle="Colectare și transfer" nav={nav} render={page} />,
);
