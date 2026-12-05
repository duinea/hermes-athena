import { createContext, Fragment, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import "./theme.css";

export type Row = Record<string, any>;
type Identity = { username: string; role: string };
type Session = Identity & { request: (path: string, init?: RequestInit) => Promise<Response> };
const Context = createContext<Session | null>(null);
export const useSession = () => useContext(Context)!;
export const jsonPost = (body?: unknown, method = "POST"): RequestInit => ({
  method,
  ...(body === undefined
    ? {}
    : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
});
export const idPath = (id: string) => encodeURIComponent(id);
export function useQuery<T>(path: string | null, poll = 0) {
  const { request } = useSession();
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => setRevision((x) => x + 1), []);
  const [result, setResult] = useState<{ key: string | null; data?: T; error?: string }>({ key: null });
  useEffect(() => {
    if (!path) return;
    let active = true;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function read() {
      try {
        const response = await request(path!, { signal: controller.signal });
        const data = (await response.json()) as T;
        if (active) setResult({ key: path, data });
      } catch (e) {
        if (active) setResult({ key: path, error: errorMessage(e) });
      } finally {
        if (active && poll) timer = setTimeout(read, poll);
      }
    }
    void read();
    return () => {
      active = false;
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, request, revision, poll]);
  return { ...(result.key === path ? result : {}), refresh };
}
export function errorMessage(e: unknown) {
  return e instanceof Error ? e.message : "Cererea a eșuat.";
}
export function useAction() {
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  async function run(action: () => Promise<unknown>, success = "") {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setMessage("");
    setError("");
    try {
      await action();
      setMessage(success);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return {
    busy,
    run,
    notice: (
      <>
        {error && (
          <p role="alert" className="notice error">
            {error}
          </p>
        )}
        {message && (
          <p role="status" className="notice">
            {message}
          </p>
        )}
      </>
    ),
  };
}
export function Result({
  result,
  children,
  empty = "Nu există înregistrări.",
}: {
  result: { data?: unknown; error?: string; refresh: () => void };
  children: ReactNode;
  empty?: string;
}) {
  if (result.error)
    return (
      <div className="notice error" role="alert">
        {result.error}{" "}
        <button type="button" className="link" onClick={result.refresh}>
          Reîncearcă
        </button>
      </div>
    );
  if (result.data === undefined)
    return (
      <p role="status" className="muted">
        Se încarcă…
      </p>
    );
  if (Array.isArray(result.data) && result.data.length === 0) return <p className="empty">{empty}</p>;
  return <>{children}</>;
}
const labels: Record<string, string> = {
  pending: "În așteptare",
  running: "În lucru",
  leased: "În lucru",
  done: "Finalizat",
  failed: "Eșuat",
  ready: "Disponibil",
  published: "Publicat",
  available: "Disponibil",
  duplicate: "Pachet importat anterior",
  error: "Eroare",
  interrupted: "Întrerupt",
  analysis_error: "Eroare de analiză",
  invalid_extraction: "Extracție invalidă",
  article_ok: "Articol colectat",
  rss_ok: "Flux RSS parcurs",
  reassess: "Reevaluare",
  VALUE: "Valoare",
  analysis_pending: "Analiză în așteptare",
  model_unavailable: "Model indisponibil",
  NEEDS_REVIEW: "De revizuit",
  REVIEWED: "Revizuit",
  SUPPORTED: "Susținută",
  REFUTED: "Contrazisă",
  CONFLICTING: "Dovezi conflictuale",
  INSUFFICIENT_EVIDENCE: "Dovezi insuficiente",
  INDETERMINATE: "Nedeterminată",
  PERSON: "Persoană",
  ORGANIZATION: "Organizație",
  INSTITUTION: "Instituție",
  PLACE: "Localitate",
  CONTRACT: "Contract",
  PROJECT: "Proiect",
  HAS_ROLE_IN: "Rol în organizație",
  HEADQUARTERED_IN: "Sediu",
  SIGNED_CONTRACT: "Semnare contract",
  CONTRACT_AUTHORITY: "Autoritate contractantă",
  CONTRACT_BENEFICIARY: "Beneficiar contract",
  PROJECT_LOCATION: "Locație proiect",
  CONTRACT_AMOUNT: "Valoare contract",
  realized: "Realizată",
  planned: "Planificată",
  conditional: "Condițională",
  unknown: "Necunoscută",
  accepted: "Acceptată",
  rejected: "Respinsă",
  synthetic: "Sintetică",
  official: "Oficială",
  reviewed_osint: "OSINT revizuit",
  collect: "Colectare",
  export: "Export",
  analyze: "Analiză",
  import: "Import",
  rss: "RSS",
  analist: "Analist",
  cititor: "Cititor",
  admin: "Administrator",
};
export const tr = (value: unknown) => (value == null ? "—" : (labels[String(value)] ?? String(value)));
export const when = (value: unknown) => {
  if (!value) return "—";
  const d = new Date(String(value));
  if (!Number.isFinite(d.getTime())) return String(value);
  return new Intl.DateTimeFormat("ro-RO", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: import.meta.env.VITE_TIME_ZONE ?? "Europe/Bucharest",
  }).format(d);
};
export const datasetLabel = (value?: string) =>
  value?.startsWith("demo:") ? "Sintetic · " + value.slice(5) : value === "real" ? "Date reale" : tr(value);
export const Pill = ({ value }: { value: unknown }) => (
  <span className="pill" data-state={String(value)}>
    {tr(value)}
  </span>
);
export const Field = ({ title, children }: { title: string; children: ReactNode }) => (
  <label className="field">
    {title}
    {children}
  </label>
);
export const Section = ({
  title,
  action,
  children,
}: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
}) => (
  <section className="panel">
    <div className="panel-head">
      <h2>{title}</h2>
      {action}
    </div>
    {children}
  </section>
);
export const Facts = ({ entries }: { entries: [string, ReactNode][] }) => (
  <dl className="facts">
    {entries.map(([key, val]) => (
      <Fragment key={key}>
        <dt>{key}</dt>
        <dd>{val ?? "—"}</dd>
      </Fragment>
    ))}
  </dl>
);
export function Table({
  cols,
  rows,
  render,
}: {
  cols: string[];
  rows: Row[];
  render: (row: Row) => ReactNode[];
}) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {cols.map((x) => (
              <th key={x}>{x}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.id ?? i}>
              {render(r).map((cell, j) => (
                <td key={cols[j]}>{cell ?? "—"}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export const NavLink = ({ children, onClick }: { children: ReactNode; onClick: () => void }) => (
  <button type="button" className="link" onClick={onClick}>
    {children}
  </button>
);
type Nav = [string, string];
export type PageProps = { page: string; navigate: (page: string) => void };
export function Console({
  brand,
  subtitle,
  nav,
  render,
}: {
  brand: string;
  subtitle: string;
  nav: Nav[];
  render: (props: PageProps) => ReactNode;
}) {
  const [session, setSession] = useState<Session | null>(null);
  const [page, setPage] = useState(window.location.hash.slice(1) || nav[0][0]);
  const navTo = (id: string) => {
    window.location.hash = id;
    setPage(id);
  };
  useEffect(() => {
    const onHash = () => setPage(window.location.hash.slice(1) || nav[0][0]);
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, [nav]);
  const current = nav.find(([id]) => id === page) ?? nav[0];
  const action = useAction();
  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget,
      values = new FormData(form);
    const credential = btoa(
      Array.from(new TextEncoder().encode(values.get("username") + ":" + values.get("password")), (b) =>
        String.fromCharCode(b),
      ).join(""),
    );
    async function request(path: string, init: RequestInit = {}) {
      if (!path.startsWith("/") || path.startsWith("//")) throw new Error("Rută invalidă.");
      const headers = new Headers(init.headers);
      headers.set("Authorization", "Basic " + credential);
      const deadline = AbortSignal.timeout(path.startsWith("/graph?") ? 15000 : 120000);
      const signal = init.signal ? AbortSignal.any([deadline, init.signal]) : deadline;
      const response = await fetch("/api" + path, {
        ...init,
        signal,
        headers,
        cache: "no-store",
        redirect: "error",
        credentials: "omit",
      });
      if (!response.ok) {
        if (response.status === 401) setSession(null);
        const info = await response.json().catch(() => ({}));
        const detail =
          typeof info.detail === "string"
            ? info.detail
            : Array.isArray(info.detail)
              ? info.detail
                  .map((v: Row) => [v.loc?.slice(1)?.join("."), v.msg].filter(Boolean).join(" · "))
                  .join(" / ")
              : null;
        throw new Error(detail || "Eroare HTTP " + response.status);
      }
      return response;
    }
    await action.run(async () => {
      const identity: Identity = await (await request("/me")).json();
      form.reset();
      setSession({ ...identity, request });
    });
  }
  const logo = (
    <div className="brand">
      <span className="sigil" aria-hidden="true">
        {brand[0]}
      </span>
      <div>
        <strong>{brand}</strong>
        <small>{subtitle}</small>
      </div>
    </div>
  );
  if (!session)
    return (
      <main className={"login " + brand.toLowerCase()}>
        <section className="login-card">
          {logo}
          <h1>Autentificare</h1>
          <form onSubmit={login}>
            <Field title="Utilizator">
              <input required name="username" autoComplete="username" autoFocus maxLength={120} />
            </Field>
            <Field title="Parolă">
              <input
                required
                type="password"
                name="password"
                autoComplete="current-password"
                maxLength={1024}
              />
            </Field>
            {action.notice}
            <button disabled={action.busy}>{action.busy ? "Se verifică…" : "Intră în aplicație"}</button>
          </form>
        </section>
      </main>
    );
  return (
    <Context.Provider value={session}>
      <div className={"workspace " + brand.toLowerCase()}>
        <aside className="sidebar">
          {logo}
          <nav aria-label="Navigare principală">
            {nav.map(([id, label]) => (
              <button
                key={id}
                aria-current={current[0] === id ? "page" : undefined}
                onClick={() => navTo(id)}
              >
                {label}
              </button>
            ))}
          </nav>
          <div className="account">
            <strong>{session.username}</strong>
            <small>{tr(session.role)}</small>
            <button onClick={() => setSession(null)}>Deconectare</button>
          </div>
        </aside>
        <main className="content">
          <header className="top">
            <span>{brand}</span>
            <span aria-hidden="true">/</span>
            {subtitle}
          </header>
          <h1>{current[1]}</h1>
          <div key={current[0]}>{render({ page: current[0], navigate: navTo })}</div>
        </main>
      </div>
    </Context.Provider>
  );
}
export function Dashboard({
  metrics,
  navigate,
}: {
  metrics: Record<string, [string, string]>;
  navigate: (p: string) => void;
}) {
  const result = useQuery<Record<string, number>>("/dashboard", 10000);
  return (
    <>
      <Result result={result}>
        <div className="metrics">
          {Object.entries(metrics).map(([field, [label, page]]) => (
            <button className="metric" key={field} onClick={() => navigate(page)}>
              <span>{label}</span>
              <strong>{result.data?.[field]?.toLocaleString("ro-RO") ?? "—"}</strong>
            </button>
          ))}
        </div>
      </Result>
      <Section title="Activitate recentă">
        <Jobs compact />
      </Section>
    </>
  );
}
export function Jobs({ compact = false }: { compact?: boolean }) {
  const list = useQuery<Row[]>("/jobs", 4000);
  const { request, role } = useSession();
  const action = useAction();
  return (
    <>
      {action.notice}
      <Result result={list} empty="Niciun job înregistrat.">
        <Table
          rows={(list.data ?? []).slice(0, compact ? 6 : 200)}
          cols={["Operațiune", "Stare", "Încercări", "Creat", "Rezultat"]}
          render={(r) => [
            tr(r.kind),
            <Pill value={r.state} />,
            r.attempts,
            when(r.created_at),
            <>
              {r.error_code || "—"}{" "}
              {r.state === "failed" && role !== "cititor" && (
                <NavLink
                  onClick={() =>
                    void action.run(async () => {
                      await request("/jobs/" + idPath(r.id) + "/retry", jsonPost());
                      list.refresh();
                    }, "Jobul a fost repus în coadă.")
                  }
                >
                  Reîncearcă
                </NavLink>
              )}
            </>,
          ]}
        />
      </Result>
    </>
  );
}
