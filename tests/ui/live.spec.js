import { test, expect } from "@playwright/test";
// Targets are explicitly configured loopback port-forwards to the independent UI Services.
for (const app of ["HERMES", "ATHENA"]) {
  test("Service " + app + " • autentificare și date din API", async ({ page }) => {
    test.skip(!process.env.UI_LIVE_ONLY, "Necesită Services Kubernetes și conturi locale.");
    const url = new URL(process.env[app + "_UI_URL"]);
    expect(["127.0.0.1", "localhost", "[::1]"]).toContain(url.hostname);
    const external = [];
    page.on("request", (r) => {
      if (new URL(r.url()).origin !== url.origin) external.push(r.url());
    });
    await page.goto(url.href);
    await page.getByLabel("Utilizator").fill(process.env[app + "_UI_USER"]);
    await page.getByLabel("Parolă").fill(process.env[app + "_UI_PASSWORD"]);
    const data = page.waitForResponse((r) => new URL(r.url()).pathname === "/api/dashboard");
    await page.getByRole("button", { name: "Intră în aplicație" }).click();
    expect((await data).ok()).toBeTruthy();
    await expect(page.getByRole("heading", { name: "Tablou de bord" })).toBeVisible();
    const list = page.waitForResponse(
      (r) => new URL(r.url()).pathname === (app === "HERMES" ? "/api/sources" : "/api/documents"),
    );
    await page
      .getByRole("navigation")
      .getByRole("button", { name: app === "HERMES" ? "Surse" : "Documente", exact: true })
      .click();
    expect((await list).ok()).toBeTruthy();
    await expect(page.getByRole("alert")).toHaveCount(0);
    expect(external).toEqual([]);
  });
}
