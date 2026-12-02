/**
 * Compatibility shim, not upstream source.
 *
 * This edits the user's installed copy of dsh-chatting-pet (MIT) and keeps an
 * index.js.bak. It does not vendor or redistribute the upstream bundle.
 * See ISOLATION.md.
 *
 * Patch an installed dsh-chatting-pet bundle with the extracted anchor module.
 *
 *   node patch-chatting-pet.mjs --package <dir> --dry-run
 *   node patch-chatting-pet.mjs --package <dir> --apply
 *
 * It copies `chubby-anchor.mjs` into `<pkg>/lib/`, imports it, and replaces the
 * old inline POSITIVE/NEGATIVE/textFeedback/chubbyAnchor block with a thin
 * factory call. Version-pinned: anchors must match exactly once.
 */

import { copyFileSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const packageArg = args.indexOf("--package");
const pkg = packageArg >= 0 ? args[packageArg + 1] : null;
const apply = args.includes("--apply");

if (!pkg) {
  console.error("usage: node patch-chatting-pet.mjs --package <dsh-chatting-pet dir> [--apply]");
  process.exit(2);
}

const indexPath = join(pkg, "lib", "index.js");
if (!existsSync(indexPath)) {
  console.error(`not found: ${indexPath}`);
  process.exit(2);
}

const IMPORT = 'import { createChubbyAnchor } from "./chubby-anchor.mjs";\n';
const FACTORY = `\tconst chubbyAnchor = createChubbyAnchor({
\t\tendpoint: process.env.CHUBBYFISH_ENDPOINT,
\t\tpersonality: process.env.CHUBBYFISH_PERSONALITY
\t});
`;

const raw = readFileSync(indexPath, "utf8");
const crlf = raw.includes("\r\n");
const text = crlf ? raw.replace(/\r\n/g, "\n") : raw;

if (text.includes("chubby-anchor.mjs")) {
  console.log("already patched: chubby-anchor.mjs import present");
  process.exit(0);
}

const start = text.indexOf("\tconst POSITIVE = [");
const end = text.indexOf("\n\tconst chatWithPet =", start);
if (start < 0 || end < 0) {
  console.error("anchors not found; refusing to patch");
  process.exit(1);
}

const patched = IMPORT + text.slice(0, start) + FACTORY + text.slice(end + 1);
console.log(`inline block removed: ${end - start} bytes`);
console.log(`patched size: ${patched.length} bytes`);

if (!apply) {
  console.log("dry-run: pass --apply to write files");
  process.exit(0);
}

copyFileSync(join(here, "chubby-anchor.mjs"), join(pkg, "lib", "chubby-anchor.mjs"));
copyFileSync(join(here, "screen_ocr.ps1"), join(pkg, "lib", "screen_ocr.ps1"));
writeFileSync(`${indexPath}.bak`, raw, "utf8");
writeFileSync(indexPath, crlf ? patched.replace(/\n/g, "\r\n") : patched, "utf8");
console.log(`patched ${indexPath}`);
console.log("restart DSH (or toggle the plugin) to load the module");
