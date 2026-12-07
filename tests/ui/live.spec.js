import { test, expect } from "@playwright/test";
// Covers both the loopback gateway with Keycloak and standalone UI port-forwards.
for (const app of ["HERMES", "ATHENA"]) {
  test("Service " + app + " • autentificare și date din API", async ({ page }) => {
    test.skip(!process.env.UI_LIVE_ONLY, "Necesită Services Kubernetes și conturi locale.");
    const url = new URL(process.env[app + "_UI_URL"]);
    const gateway = url.hostname === app.toLowerCase() + ".localhost";
    if (!gateway) expect(["127.0.0.1", "localhost", "[::1]"]).toContain(url.hostname);
    const allowed = [url.origin];
    if (gateway) allowed.push("http://auth.localhost:8088");
    const external = [];
    page.on("request", (r) => {
      if (!allowed.includes(new URL(r.url()).origin)) external.push(new URL(r.url()).origin);
    });
    await page.goto(url.href);
    await expect(page.getByRole("heading", { name: "Autentificare" })).toBeVisible();
    if (gateway) {
      expect(new URL(page.url()).origin).toBe("http://auth.localhost:8088");
      expect(new URL(page.url()).pathname).toContain("/realms/" + app.toLowerCase() + "/");
      await expect(page.locator(".display-name")).toHaveText(app === "HERMES" ? "Hermes" : "Athena");
    }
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
    if (gateway) {
      await page.reload();
      await expect(page.getByRole("navigation")).toBeVisible();
      await page.getByRole("button", { name: "Deconectare" }).click();
      await expect(page.getByRole("heading", { name: "Autentificare" })).toBeVisible();
      expect(new URL(page.url()).origin).toBe("http://auth.localhost:8088");
    }
    expect(external).toEqual([]);
  });
}
