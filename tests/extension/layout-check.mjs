// Measures the production markup and CSS in Chrome frames without installing the extension.
import assert from "node:assert/strict";
import {execFile} from "node:child_process";
import {mkdtemp, readFile, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import {promisify} from "node:util";

const chrome = process.argv[2];
if (!chrome) throw new Error("Pass the absolute path of an installed Chrome executable.");
const directory = await mkdtemp(join(tmpdir(), "srdc-layout-"));
const html = await readFile(new URL("../../extension/popup.html", import.meta.url), "utf8");
const css = await readFile(new URL("../../extension/popup.css", import.meta.url), "utf8");
function frameContent(view) {
  return html.replace('data-view="popup"', `data-view="${view}"`)
    .replace('<link rel="stylesheet" href="popup.css">', `<style>${css}</style>`)
    .replace(/<script type="module"[^>]*><\/script>/, "")
    .replaceAll("&", "&amp;").replaceAll('"', "&quot;").replaceAll("<", "&lt;");
}
const probe = `<!doctype html><meta charset="utf-8"><title>SRDC layout fixture</title>
<iframe id="popup" srcdoc="${frameContent("popup")}" width="250" height="650"></iframe>
<iframe id="desktop" srcdoc="${frameContent("dashboard")}" width="1160" height="700"></iframe>
<iframe id="mobile" srcdoc="${frameContent("dashboard")}" width="390" height="700"></iframe>
<pre id="measurements"></pre>
<script>
addEventListener("load", () => {
  const measure = id => {
    const doc = document.getElementById(id).contentDocument;
    const nav = doc.querySelector("nav");
    const buttons = [...nav.querySelectorAll("button")].filter(button => button.getClientRects().length);
    return {
      width: doc.documentElement.getBoundingClientRect().width,
      height: doc.body.getBoundingClientRect().height,
      navRows: new Set(buttons.map(button => Math.round(button.getBoundingClientRect().top))).size,
      mainWidth: doc.querySelector("main").getBoundingClientRect().width,
      shell: doc.defaultView.getComputedStyle(doc.querySelector(".shell")).display,
    };
  };
  document.getElementById("measurements").textContent = JSON.stringify({
    popup: measure("popup"), desktop: measure("desktop"), mobile: measure("mobile"),
  });
});
</script>`;
const fixture = join(directory, "fixture.html");
await writeFile(fixture, probe);
const {stdout} = await promisify(execFile)(chrome, [
  "--headless", "--no-first-run", "--disable-background-networking",
  `--user-data-dir=${join(directory, "profile")}`, "--dump-dom", pathToFileURL(fixture).href,
], {windowsHide: true, timeout: 30000});
const match = stdout.match(/<pre id="measurements">(\{[^<]*\})<\/pre>/);
assert.ok(match, "Chrome did not return layout measurements.");
const result = JSON.parse(match[1]);
assert.equal(result.popup.width, 412);
assert.equal(result.popup.navRows, 1);
assert.ok(result.popup.height < 440, "Default popup layout is too tall.");
assert.equal(result.desktop.shell, "grid");
assert.ok(result.desktop.mainWidth >= 850);
assert.equal(result.mobile.shell, "block");
assert.ok(result.mobile.mainWidth <= 390);
console.log(JSON.stringify(result, null, 2));
