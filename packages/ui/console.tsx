import { createContext, Fragment, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { browserAuth } from "./auth";
import type Keycloak from "keycloak-js";
import { Icon } from "./icons";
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
  discover: "Descoperire articole",
  discovery_pending: "Configurare în așteptare",
  discovery_ok: "Articole identificate",
  collection_model_unavailable: "Model de colectare indisponibil",
  collection_model_invalid: "Selecție AI invalidă",
  no_article_links: "Niciun link către articole identificat",
  robots_denied: "Site-ul blochează colectarea prin robots.txt",
  robots_unavailable: "Regulile robots.txt nu au putut fi verificate",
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
function makeRequest(authorization: () => Promise<string>, unauthorized: () => void) {
    return async function request(path: string, init: RequestInit = {}) {
      if (!path.startsWith("/") || path.startsWith("//")) throw new Error("Rută invalidă.");
      const headers = new Headers(init.headers);
      headers.set("Authorization", await authorization());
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
        if (response.status === 401) {
          unauthorized();
        }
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
}
type Nav = [string, string];
export type PageProps = { page: string; navigate: (page: string) => void };
export function Console({
  brand,
  portrait,
  subtitle,
  nav,
  render,
}: {
  brand: "Hermes" | "Athena";
  portrait: string;
  subtitle: string;
  nav: Nav[];
  render: (props: PageProps) => ReactNode;
}) {
  const [session, setSession] = useState<Session | null>(null);
  const [page, setPage] = useState(window.location.hash.slice(1) || nav[0][0]);
  const [menuOpen, setMenuOpen] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const navTo = (id: string) => {
    setMenuOpen(false);
    window.scrollTo(0, 0);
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
  const [authMode, setAuthMode] = useState<"loading" | "local" | "keycloak">("loading");
  const [authError, setAuthError] = useState("");
  const client = useRef<Keycloak | null>(null);
  useEffect(() => {
    let active = true;
    async function start() {
      const kc = await browserAuth();
      if (!active) return;
      if (!kc) {
        setAuthMode("local");
        return;
      }
      client.current = kc;
      setAuthMode("keycloak");
      const loginAgain = () => { void kc.login(); };
      const request = makeRequest(async () => {
        try {
          await kc.updateToken(30);
        } catch {
          loginAgain();
          throw new Error("Sesiunea a expirat.");
        }
        return "Bearer " + kc.token;
      }, loginAgain);
      const identity: Identity = await (await request("/me")).json();
      if (active) {
        setPage(window.location.hash.slice(1) || nav[0][0]);
        setSession({ ...identity, request });
      }
    }
    void start().catch((e) => { if (active) setAuthError(errorMessage(e)); });
    return () => { active = false; };
  }, [nav]);
  function logout() {
    if (client.current) void client.current.logout({ redirectUri: window.location.origin + "/" });
    else setSession(null);
  }
  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget,
      values = new FormData(form);
    const credential = btoa(
      Array.from(new TextEncoder().encode(values.get("username") + ":" + values.get("password")), (b) =>
        String.fromCharCode(b),
      ).join(""),
    );
    const request = makeRequest(async () => "Basic " + credential, () => {
      setShowPassword(false);
      setSession(null);
    });
    await action.run(async () => {
      const identity: Identity = await (await request("/me")).json();
      form.reset();
      setShowPassword(false);
      setMenuOpen(false);
      setSession({ ...identity, request });
    });
  }
  const hermes = brand === "Hermes";
  const mission = hermes
    ? "Colectează articole din sursele tale și pregătește pachete semnate pentru transfer."
    : "Explorează relațiile dintre entități și verifică afirmațiile pe baza dovezilor.";
  const logo = (
    <div className="brand">
      <span className="sigil">
        <Icon name="emblem" />
      </span>
      <div>
        <strong>{brand}</strong>
        <small>{subtitle}</small>
      </div>
    </div>
  );
  if (authError) return <main className={"login " + brand.toLowerCase()}><p role="alert">{authError}</p>
    <button onClick={() => window.location.reload()}>Reîncearcă</button>
    {client.current && <button onClick={logout}>Deconectare</button>}</main>;
  if (!session && authMode !== "local") return <p role="status">Se verifică sesiunea…</p>;
  if (!session)
    return (
      <main className={"login " + brand.toLowerCase()}>
        <header className="masthead">
          <div className="suite">
            <span className="suite-mark">
              <Icon name="emblem" />
            </span>
            Hermes <i>/</i> Athena
          </div>
          <span className="host">
            <Icon name="host" />
            {window.location.hostname}
          </span>
        </header>
        <div className="login-layout">
          <section className="cover" aria-label={brand}>
            <img className="cover-portrait" src={portrait} alt="" />
            <span className="cover-label">
              <i />
              {subtitle}
            </span>
            <div className="cover-copy">
              <div className="display-name">{brand}</div>
              <p>{mission}</p>
            </div>
          </section>
          <section className="login-card">
            <div className="login-inner">
              <div className="overline">
                <span />
                Acces operator
              </div>
              <h1>Autentificare</h1>
              <p className="login-intro">Introdu datele contului tău {brand}.</p>
              <form onSubmit={login}>
                <Field title="Utilizator">
                  <span className="input-wrap">
                    <Icon name="user" />
                    <input
                      required
                      name="username"
                      placeholder="Nume de utilizator"
                      autoComplete="username"
                      maxLength={120}
                    />
                  </span>
                </Field>
                <div className="field">
                  <label htmlFor="login-password">Parolă</label>
                  <div className="input-wrap">
                    <Icon name="lock" />
                    <input
                      id="login-password"
                      required
                      type={showPassword ? "text" : "password"}
                      name="password"
                      placeholder="Introdu parola"
                      autoComplete="current-password"
                      maxLength={1024}
                    />
                    <button
                      className="eye-button"
                      type="button"
                      aria-label={showPassword ? "Ascunde parola" : "Afișează parola"}
                      onClick={() => setShowPassword(!showPassword)}
                    >
                      <Icon name={showPassword ? "hidden" : "eye"} />
                    </button>
                  </div>
                </div>
                {action.notice}
                <button className="enter" disabled={action.busy}>
                  {action.busy ? "Se verifică…" : "Intră în aplicație"}
                  <Icon name="arrow" />
                </button>
              </form>
            </div>
          </section>
        </div>
      </main>
    );
  const dashboard = current[0] === "dashboard";
  const shortcut = hermes
    ? session.role === "cititor"
      ? ["articles", "Consultă articolele"]
      : ["collect", "Colectează un articol"]
    : ["graph", "Explorează graful"];
  return (
    <Context.Provider value={session}>
      <div className={"workspace " + brand.toLowerCase()}>
        <aside className="sidebar">
          <div className="sidebar-head">
            {logo}
            <button
              type="button"
              className="mobile-menu"
              aria-label="Meniu principal"
              aria-controls="app-navigation"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen(!menuOpen)}
            >
              <Icon name={menuOpen ? "close" : "menu"} />
            </button>
          </div>
          <div className={"sidebar-body" + (menuOpen ? " is-open" : "")} id="app-navigation">
            <nav aria-label="Navigare principală">
              {nav.map(([id, label]) => (
                <button
                  key={id}
                  aria-current={current[0] === id ? "page" : undefined}
                  onClick={() => navTo(id)}
                >
                  <Icon name={id} />
                  {label}
                </button>
              ))}
            </nav>
            <div className="account">
              <span className="avatar" aria-hidden="true">
                {Array.from(session.username)[0]?.toLocaleUpperCase("ro")}
              </span>
              <div>
                <strong>{session.username}</strong>
                <small>{tr(session.role)}</small>
              </div>
              <button aria-label="Deconectare" title="Deconectare" onClick={logout}>
                <Icon name="logout" />
              </button>
            </div>
          </div>
        </aside>
        <main className="content">
          <header className="top">
            <div className="crumb">
              <Icon name={current[0]} />
              <span>{brand}</span>
              <i>/</i>
              {current[1]}
            </div>
            <span className="date">
              <Icon name="calendar" />
              {new Intl.DateTimeFormat("ro-RO", { day: "numeric", month: "long", year: "numeric" }).format(
                new Date(),
              )}
            </span>
          </header>
          {dashboard ? (
            <section className="overview">
              <img src={portrait} alt="" />
              <div className="overview-copy">
                <div className="cover-label">
                  <i />
                  {subtitle}
                </div>
                <h1>{current[1]}</h1>
                <p>{mission}</p>
                <button className="hero-action" onClick={() => navTo(shortcut[0])}>
                  {shortcut[1]}
                  <Icon name="arrow" />
                </button>
              </div>
            </section>
          ) : (
            <h1 className="page-title">{current[1]}</h1>
          )}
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
              <span className="metric-icons">
                <span className="metric-icon">
                  <Icon name={page} />
                </span>
                <Icon name="diagonal" />
              </span>
              <strong>{result.data?.[field]?.toLocaleString("ro-RO") ?? "—"}</strong>
              <span className="metric-label">{label}</span>
            </button>
          ))}
        </div>
      </Result>
      <Section
        title="Activitate recentă"
        action={
          <NavLink onClick={() => navigate("jobs")}>
            Toate joburile <Icon name="arrow" />
          </NavLink>
        }
      >
        <Jobs compact />
      </Section>
    </>
  );
}
export function Jobs({ compact = false }: { compact?: boolean }) {
  const list = useQuery<Row[]>("/jobs", 4000);
  const gpu = useQuery<Row>("/gpu", 4000);
  const { request, role } = useSession();
  const action = useAction();
  return (
    <>
      {gpu.data?.shared && <p role="status">
        GPU · {gpu.data.owner ? "rezervat de " + gpu.data.owner : "liber"}
        {gpu.data.waiting.length > 0 && " · În așteptare: " + gpu.data.waiting.join(", ")}
      </p>}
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
