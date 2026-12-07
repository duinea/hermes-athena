import Keycloak from "keycloak-js";

export async function browserAuth() {
  const response = await fetch("/api/auth/config", { cache: "no-store", redirect: "error" });
  if (!response.ok) throw new Error("Configurația de autentificare este indisponibilă.");
  const settings = await response.json();
  if (settings.provider === "local") return null;
  if (settings.provider !== "keycloak") throw new Error("Configurație de autentificare necunoscută.");
  const client = new Keycloak(settings);
  await client.init({ onLoad: "login-required", pkceMethod: "S256", checkLoginIframe: false });
  return client;
}
