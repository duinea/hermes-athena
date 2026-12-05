import { useState } from "react";
import type { FormEvent } from "react";
import {
  Facts,
  Field,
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
export const statuses = ["SUPPORTED", "REFUTED", "CONFLICTING", "INSUFFICIENT_EVIDENCE", "INDETERMINATE"];
export const predicates = [
  "HAS_ROLE_IN",
  "HEADQUARTERED_IN",
  "SIGNED_CONTRACT",
  "CONTRACT_AUTHORITY",
  "CONTRACT_BENEFICIARY",
  "PROJECT_LOCATION",
  "CONTRACT_AMOUNT",
];
export const types = ["PERSON", "ORGANIZATION", "INSTITUTION", "PLACE", "CONTRACT", "PROJECT"];
export function ReferenceView({ record: r }: { record: Row }) {
  return (
    <details>
      <summary>
        {r.subject_name ?? r.record_key} · versiunea {r.snapshot}
      </summary>
      <Facts
        entries={[
          ["Înregistrare", r.record_key],
          ["ID versiune", r.id],
          ["Set de date", datasetLabel(r.dataset)],
          ["Tip sursă", tr(r.source_class)],
          ["Origine", r.origin],
          ["Validitate", [r.valid_from, r.valid_to].join(" – ")],
          ["Subiect", r.subject_key],
          ["Predicat", tr(r.predicate)],
          [
            "Obiect / valoare",
            r.object_key ?? [r.amount, r.currency, r.vat].filter((x) => x != null).join(" "),
          ],
          ["Statut", tr(r.modality)],
          ["Negație", r.negated == null ? "—" : r.negated ? "Da" : "Nu"],
          ["Rol", r.role],
          ["Context", r.context],
          ["Atribuire", r.attribution],
          ["Revizuită de", r.reviewer],
          ["Justificare", r.justification],
          ["Origini SHA-256", r.origin_hashes?.join(", ")],
        ]}
      />
    </details>
  );
}
export function Highlight({ text, evidence }: { text: string; evidence: Row }) {
  const chars = Array.from(text);
  const { start, end, quote } = evidence;
  if (
    !Number.isInteger(start) ||
    !Number.isInteger(end) ||
    start < 0 ||
    end > chars.length ||
    start >= end ||
    chars.slice(start, end).join("") !== quote
  )
    return (
      <p className="notice error" role="alert">
        Fragmentul nu corespunde pozițiilor înregistrate în această versiune.
      </p>
    );
  return (
    <p className="text">
      {chars.slice(0, start).join("")}
      <mark>{quote}</mark>
      {chars.slice(end).join("")}
    </p>
  );
}
function score(n: unknown, suffix: string) {
  return typeof n === "number" ? n.toLocaleString("ro-RO") + suffix : "Nedisponibil";
}
export function DocumentFacts({ doc }: { doc: Row }) {
  return (
    <Facts
      entries={[
        ["Articol", doc.title],
        ["Revizie", doc.revision_id],
        ["Sursă", doc.source?.name ?? doc.source_id],
        ["Set de date", datasetLabel(doc.dataset)],
        ["URL canonic", doc.canonical_url],
        ["Publicare", when(doc.published_at)],
        ["Colectare", when(doc.collected_at)],
        ["Import", when(doc.imported_at)],
        ["SHA-256", doc.content_hash ?? doc.text_sha256],
      ]}
    />
  );
}
export function ClaimInspector({ id, onReview }: { id: string; onReview?: () => void }) {
  const result = useQuery<Row>("/claims/" + idPath(id));
  const { request, role } = useSession();
  const action = useAction();
  const [quote, setQuote] = useState(0);
  const c = result.data?.claim ?? {},
    a = result.data?.assessment ?? {},
    doc = result.data?.document ?? {},
    evidence: Row[] = result.data?.evidence ?? [],
    refs: Row[] = result.data?.references ?? [];
  function review(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget,
      f = new FormData(form);
    void action.run(async () => {
      await request(
        "/reviews",
        jsonPost({ claim_id: id, decision: f.get("decision"), reason: f.get("reason") }),
      );
      form.reset();
      result.refresh();
      onReview?.();
    }, "Decizia a fost înregistrată.");
  }
  return (
    <Section title="Inspector de dovezi">
      <Result result={result}>
        <h3>{tr(c.predicate)}</h3>
        <Facts
          entries={[
            ["Afirmație", c.id],
            ["Modalitate", tr(c.modality)],
            ["Negație", c.negated == null ? "Necunoscută" : c.negated ? "Da" : "Nu"],
            ["Atribuire", c.attribution],
            ["Eveniment", c.event_date],
            ["Context", c.context],
            ["Rol", c.role],
            ["Valoare", c.amount == null ? "—" : [c.amount, c.currency, c.vat].filter(Boolean).join(" ")],
            ["Evaluare", <Pill value={a.status} />],
            ["Stare revizuire", <Pill value={c.review_state} />],
            ["Scor de susținere", score(a.evidence_support_score, "/100")],
            ["Acoperire", score(a.verification_coverage, "%")],
            ["Verificări", `${a.M ?? "—"} susținute · ${a.C ?? "—"} acoperite · ${a.A ?? "—"} aplicabile`],
            ["Politică", a.policy_version],
          ]}
        />
        <Table
          cols={["Verificare", "Referințe favorabile", "Referințe contrare"]}
          rows={a.checks ?? []}
          render={(r) => [tr(r.id), r.support?.join(", ") || "—", r.oppose?.join(", ") || "—"]}
        />
        <h3>Fragment în textul importat</h3>
        <DocumentFacts doc={doc} />
        {evidence.length > 1 && (
          <Field title="Fragment">
            <select value={quote} onChange={(e) => setQuote(Number(e.target.value))}>
              {evidence.map((r, i) => (
                <option key={r.id} value={i}>
                  {i + 1} · {r.start}–{r.end}
                </option>
              ))}
            </select>
          </Field>
        )}
        {evidence[quote] && typeof doc.text === "string" ? (
          <Highlight text={doc.text} evidence={evidence[quote]} />
        ) : (
          <p>Fără fragment disponibil.</p>
        )}
        <h3>Referințe comparate</h3>
        {refs.length ? (
          refs.map((r) => <ReferenceView key={r.id} record={r} />)
        ) : (
          <p className="muted">Nicio referință comparată.</p>
        )}
        <details>
          <summary>Istoric evaluări</summary>
          <Table
            cols={["Moment", "Dovezi disponibile până la", "Evaluare", "Susținere", "Acoperire"]}
            rows={result.data?.history ?? []}
            render={(r) => [
              when(r.created_at),
              when(r.cutoff),
              tr(r.status),
              score(r.evidence_support_score, "/100"),
              score(r.verification_coverage, "%"),
            ]}
          />
        </details>
        {role !== "cititor" && (
          <details>
            <summary>Înregistrează o decizie de revizuire</summary>
            <form onSubmit={review}>
              <Field title="Decizie">
                <select name="decision">
                  <option value="accepted">Acceptă extracția</option>
                  <option value="rejected">Respinge extracția</option>
                </select>
              </Field>
              <Field title="Motivul deciziei">
                <textarea name="reason" required minLength={3} maxLength={900} />
              </Field>
              <button disabled={action.busy}>Înregistrează decizia</button>
            </form>
          </details>
        )}
        {action.notice}
      </Result>
    </Section>
  );
}
