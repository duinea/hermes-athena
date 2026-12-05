import { chromium } from "@playwright/test";
const browser = await chromium.launch({ headless: true });
try {
  const page = await browser.newPage({ignoreHTTPSErrors: true});
  const origin = "http://" + process.env.UI_SERVICE_HOST + ":8080";
  const unexpected = [];
  page.on("request", r => {
    if (new URL(r.url()).origin !== origin) unexpected.push(r.url());
  });
  const result = await page.goto(origin, {waitUntil:"networkidle"});
  if (!result?.ok() || !(await page.locator("#root").innerText()).trim()) {
    throw Error("local UI failed");
  }
  if (unexpected.length) throw Error("external resources requested by UI");
  for (const address of ["https://1.1.1.1/", "https://example.com/"]) {
    let blocked = false;
    try { await page.goto(address, {timeout: 7000}); }
    catch (error) {
      if (!/TIMED_OUT|TIMEOUT|Timeout|NAME_NOT_RESOLVED|CONNECTION_REFUSED|ADDRESS_UNREACHABLE|NETWORK_CHANGED/i.test(String(error))) throw error;
      blocked = true;
    }
    if (!blocked) throw Error("unexpected browser egress to " + address);
  }
  console.log("Local UI rendered. External IP and name navigation blocked.");
} finally {
  await browser.close();
}
