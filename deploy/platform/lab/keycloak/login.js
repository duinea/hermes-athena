const toggle = document.querySelector(".eye-button");
const password = document.querySelector("#login-password");
const path = toggle.querySelector("path");
const eye = path.getAttribute("d");
toggle.addEventListener("click", () => {
  const visible = password.type === "password";
  password.type = visible ? "text" : "password";
  toggle.setAttribute("aria-label", visible ? "Ascunde parola" : "Afișează parola");
  path.setAttribute("d", visible ? "m3 3 18 18 M10 5q7-1 12 7l-3 4 M15 18Q7 22 2 12l3-4" : eye);
});
document.querySelector("form").addEventListener("submit", () => {
  const submit = document.querySelector(".enter");
  submit.disabled = true;
  submit.querySelector("span").textContent = "Se verifică…";
});
window.addEventListener("pageshow", () => {
  const submit = document.querySelector(".enter");
  submit.disabled = false;
  submit.querySelector("span").textContent = "Intră în aplicație";
});
