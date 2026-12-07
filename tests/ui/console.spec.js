import { test, expect } from "@playwright/test";
test.skip(!!process.env.UI_LIVE_ONLY, "Profilul live nu rulează fixtures.");
const origins = { hermes: "http://127.0.0.1:4191", athena: "http://127.0.0.1:4192" };
const sampleSource = {
  id: "source-a",
  name: "Redacția de test",
  active: true,
  domains: ["example.org"],
  kind: "html",
  interval_minutes: 60,
};
const quote = "Atelierul Nord va semna acordul.";
const article = {
  id: "doc-a",
  title: "Acordul atelierului",
  revision_id: "rev-a",
  dataset: "demo:ui",
  text: "📚 " + quote + ' Marcaj arhivat <img src="https://example.invalid/arhiva.png">.',
  source: { name: "Gazeta sintetică" },
};
const n1 = { id: "org-a", label: "Atelierul Nord", type: "ORGANIZATION", dataset: "demo:ui" };
const n2 = { id: "contract-a", label: "Acordul 12", type: "CONTRACT", dataset: "demo:ui" };
const relation = {
  id: "claim-a",
  source: n1.id,
  target: n2.id,
  predicate: "SIGNED_CONTRACT",
  status: "INSUFFICIENT_EVIDENCE",
  modality: "planned",
  negated: false,
  review_state: "NEEDS_REVIEW",
};
async function open(page, app, respond, role = "analist") {
  const unexpected = [];
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== origins[app]) {
      unexpected.push(url.origin);
      return route.abort();
    }
    if (!url.pathname.startsWith("/api/")) return route.continue();
    if (url.pathname === "/api/auth/config") return route.fulfill({ json: { provider: "local" } });
    if (route.request().headers().authorization !== "Basic " + Buffer.from("ui:test-only").toString("base64"))
      return route.fulfill({ status: 401, json: { detail: "Autentificare necesară" } });
    const p = url.pathname.slice(4);
    if (p === "/me") return route.fulfill({ json: { username: "ui", role } });
    if (p === "/gpu") return route.fulfill({ json: { shared: false } });
    if (p === "/jobs") return route.fulfill({ json: [] });
    if (p === "/dashboard")
      return route.fulfill({
        json:
          app === "hermes"
            ? { sources: 1, articles: 0, exports: 0, jobs: 0 }
            : { documents: 1, imports: 1, entities: 2, claims: 1, jobs: 0 },
      });
    const response = await respond(p, route.request(), url);
    if (response === undefined) {
      unexpected.push(p);
      return route.fulfill({ status: 404, json: { detail: "Rută fără fixture" } });
    }
    return route.fulfill({ json: response });
  });
  await page.goto(origins[app]);
  await page.getByLabel("Utilizator").fill("ui");
  await page.getByLabel("Parolă").fill("test-only");
  await page.getByRole("button", { name: "Intră în aplicație" }).click();
  await expect(page.getByRole("heading", { name: "Tablou de bord" })).toBeVisible();
  return unexpected;
}
const nav = (page, name) => page.getByRole("navigation").getByRole("button", { name, exact: true }).click();
test("Hermes • colectare pe sursa activă și istoric de versiune", async ({ page }) => {
  let collected;
  const unexpected = await open(page, "hermes", (p, req) => {
    if (p === "/sources") return [sampleSource];
    if (p === "/collect") {
      collected = req.postDataJSON();
      return { id: "job-a" };
    }
    if (p === "/articles")
      return [
        {
          id: "rev-a",
          title: article.title,
          source_name: sampleSource.name,
          duplicate_count: 1,
          article_id: "article-a",
        },
      ];
    if (p === "/articles/rev-a") return { ...article, article_id: "article-a" };
  });
  await nav(page, "Colectare");
  await page.getByLabel("URL articol").fill("https://example.org/stire");
  await page.getByRole("button", { name: "Programează colectarea" }).click();
  await expect(page.getByRole("status")).toContainText("înregistrată");
  expect(collected).toEqual({ source_id: "source-a", url: "https://example.org/stire" });
  await nav(page, "Articole");
  await page.getByRole("button", { name: article.title }).click();
  await expect(page.getByText(article.text, { exact: true })).toBeVisible();
  expect(unexpected).toEqual([]);
});
test("Athena • validarea este programată după upload", async ({ page }) => {
  let uploaded = false;
  await open(page, "athena", (p, req) => {
    if (p === "/imports" && req.method() === "POST") {
      expect(req.headers()["content-type"]).toContain("multipart/form-data");
      uploaded = true;
      return { id: "imp-a", job_id: "job-a" };
    }
    if (p === "/imports") return uploaded ? [{ id: "imp-a", state: "pending" }] : [];
  });
  await nav(page, "Importuri");
  await page
    .getByLabel("Arhivă ZIP")
    .setInputFiles({ name: "synthetic.zip", mimeType: "application/zip", buffer: Buffer.from("UI fixture") });
  await page.getByRole("button", { name: "Trimite la validare" }).click();
  await expect(page.getByText("imp-a", { exact: true })).toBeVisible();
  await expect(page.getByText("În așteptare", { exact: true })).toBeVisible();
});
test("Athena • click pe nod și muchie, citat Unicode și referința consultată", async ({ page }) => {
  const unexpected = await open(page, "athena", (p) => {
    if (p === "/entities") return [n1];
    if (p === "/entities/org-a") return { ...n1, aliases: ["Atelierul"], identifiers: ["demo:atelier"] };
    if (p === "/entities/contract-a") return { ...n2, aliases: ["Acord 12"], identifiers: ["demo:12"] };
    if (p === "/graph") return { nodes: [n1, n2], edges: [relation], truncated: false };
    if (p === "/claims/claim-a")
      return {
        claim: relation,
        document: article,
        evidence: [{ id: "ev", quote, start: 2, end: 2 + Array.from(quote).length }],
        assessment: {
          ...relation,
          checks: [{ id: "SIGNED_CONTRACT", support: [], oppose: [] }],
          A: 1,
          C: 0,
          M: 0,
          evidence_support_score: null,
          verification_coverage: 0,
        },
        references: [
          {
            id: "ref",
            record_key: "R-01",
            subject_name: "Registrul sintetic",
            snapshot: 3,
            origin: "Registrul de test A",
            dataset: "demo:ui",
            source_class: "synthetic",
          },
        ],
        history: [],
      };
  });
  await nav(page, "Graf de entități");
  await page.getByLabel("Nume sau alias").fill("Atelier");
  await page.getByRole("button", { name: "Caută", exact: true }).click();
  await page.getByRole("button", { name: /Atelierul Nord · Organizație/ }).click();
  const drawing = page.getByRole("img", { name: /Graf interactiv/ });
  await expect(drawing.locator("canvas").first()).toBeVisible();
  await drawing.scrollIntoViewIfNeeded();
  await drawing.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
  const point = async (id, isEdge) =>
    drawing.evaluate(
      (el, { id, isEdge }) => {
        const item = el._cyreg.cy.getElementById(id);
        return isEdge ? item.renderedMidpoint() : item.renderedPosition();
      },
      { id, isEdge },
    );
  await drawing.click({ position: await point("contract-a", false) });
  await expect(page.getByRole("heading", { name: "Acordul 12" })).toBeVisible();
  await drawing.click({ position: await point("claim-a", true) });
  await expect(page.getByRole("heading", { name: "Inspector de dovezi" })).toBeVisible();
  await expect(page.locator("mark")).toHaveText(quote);
  await expect(page.getByText("Planificată", { exact: true }).first()).toBeVisible();
  await page.getByText("Registrul sintetic · versiunea 3").click();
  await expect(page.getByText("Registrul de test A", { exact: true })).toBeVisible();
  await expect(page.getByText("Sintetic · ui", { exact: true }).first()).toBeVisible();
  expect(unexpected).toEqual([]);
});
test("Athena • model indisponibil și rol cititor", async ({ page }) => {
  await open(
    page,
    "athena",
    (p) =>
      p === "/ai/status"
        ? { model: "model-de-test", status: "model_unavailable" }
        : p === "/imports"
          ? []
          : undefined,
    "cititor",
  );
  await nav(page, "Stare AI");
  await expect(page.getByText("Model indisponibil", { exact: true })).toBeVisible();
  await nav(page, "Importuri");
  await expect(page.getByText("Niciun pachet încărcat.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Trimite la validare" })).toHaveCount(0);
});

test("Hermes • configurarea unei surse dintr-un singur link", async ({ page }) => {
  let submitted;
  await open(page, "hermes", (path, req) => {
    if (path === "/sources") return submitted ? [sampleSource] : [];
    if (path === "/sources/site") {
      submitted = req.postDataJSON();
      return { id: "site-a", job_id: "job-a" };
    }
  }, "admin");
  await nav(page, "Surse");
  await page.getByRole("button", { name: "Adaugă sursă" }).click();
  await page.getByLabel("Adresa site-ului").fill("https://example.org");
  await page.getByRole("button", { name: "Configurează și colectează" }).click();
  await expect(page.getByRole("status")).toContainText("Site înregistrat");
  expect(submitted).toEqual({ url: "https://example.org" });
});
