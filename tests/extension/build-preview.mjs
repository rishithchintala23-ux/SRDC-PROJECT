import {cp, mkdtemp, readFile, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";

const source = new URL("../../extension/", import.meta.url);
const target = await mkdtemp(join(tmpdir(), "srdc-extension-preview-"));
await cp(source, target, {recursive: true});
const manifest = JSON.parse(await readFile(join(target, "manifest.json"), "utf8"));
manifest.name = "SRDC Shield — Development Preview";
manifest.permissions = ["storage"];
delete manifest.background;
await writeFile(join(target, "manifest.json"), JSON.stringify(manifest, null, 2));
await cp(new URL("./mock-ui.mjs", import.meta.url), join(target, "ui-transport.mjs"));
console.log(target);
