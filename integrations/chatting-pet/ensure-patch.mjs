/**
 * Check (and optionally repair) the Chubbyfish patch after a
 * dsh-chatting-pet upgrade.
 *
 *   node ensure-patch.mjs --check
 *   node ensure-patch.mjs --apply
 *   node ensure-patch.mjs --package <dir> --apply
 *
 * Exit codes: 0 = patched and current, 1 = needs repair (check mode), 2 = error.
 */

import { createHash } from "node:crypto";
import { existsSync, readFileSync, copyFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const here = dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const packageArg = args.indexOf("--package");
const apply = args.includes("--apply");

function defaultPackage() {
  const home = process.env.USERPROFILE || process.env.HOME || "";
  return join(home, ".dsh", "profiles", "desktop", "node_modules", "dsh-chatting-pet");
}

const pkg = packageArg >= 0 ? args[packageArg + 1] : defaultPackage();
if (!existsSync(pkg)) {
  console.error(`package not found: ${pkg}`);
  process.exit(2);
}

const indexPath = join(pkg, "lib", "index.js");
const modulePath = join(pkg, "lib", "chubby-anchor.mjs");
const ocrPath = join(pkg, "lib", "screen_ocr.ps1");
const ocrSource = join(here, "screen_ocr.ps1");
const observationHelper = join(pkg, "runtime", "electron-helper", "voice-module.js");
const observationModule = join(pkg, "runtime", "electron-helper", "observation-gateway.cjs");
const observationSource = join(here, "observation-gateway.cjs");
if (!existsSync(indexPath)) {
  console.error(`bundle not found: ${indexPath}`);
  process.exit(2);
}

const version = (() => {
  try {
    return JSON.parse(readFileSync(join(pkg, "package.json"), "utf8")).version;
  } catch {
    return "unknown";
  }
})();

const text = readFileSync(indexPath, "utf8");
const marked = text.includes("chubby-anchor.mjs");
const moduleSource = readFileSync(join(here, "chubby-anchor.mjs"));
const digest = (value) => createHash("sha256").update(value).digest("hex");
const moduleCurrent = existsSync(modulePath) && digest(readFileSync(modulePath)) === digest(moduleSource);
const ocrCurrent = existsSync(ocrPath) && digest(readFileSync(ocrPath)) === digest(readFileSync(ocrSource));
const observationText = existsSync(observationHelper) ? readFileSync(observationHelper, "utf8") : "";
const observationPatched = observationText.includes("observation-gateway.cjs");
const idlePatched = observationText.includes("externalRows.push(observationGateway.screenObservation");
const executorPatched = observationText.includes("announceTask('executor'") && observationText.includes("const synthetic = [");
const selfOutputPatched = observationText.includes("speaking.flag");
const observationCurrent = existsSync(observationModule) && digest(readFileSync(observationModule)) === digest(readFileSync(observationSource));

console.log(`package: ${pkg}`);
console.log(`version: ${version}`);
console.log(`index patched: ${marked}`);
console.log(`module current: ${moduleCurrent}`);
console.log(`OCR script current: ${ocrCurrent}`);
console.log(`observation patched: ${observationPatched}`);
console.log(`screen/self-play patched: ${idlePatched}`);
console.log(`executor result patched: ${executorPatched}`);
console.log(`self-output flag patched: ${selfOutputPatched}`);
console.log(`observation module current: ${observationCurrent}`);

if (marked && moduleCurrent && ocrCurrent && observationPatched && idlePatched && executorPatched && selfOutputPatched && observationCurrent) {
  console.log("ok: patch is current");
  process.exit(0);
}

if (!apply) {
  console.error("needs repair: run with --apply");
  process.exit(1);
}

if (!observationPatched) {
  const patch = join(here, "patch-observation-gateway.cjs");
  const result = spawnSync(process.execPath, [patch, "--package", pkg, "--apply"], {
    stdio: "inherit",
  });
  if (result.status !== 0) process.exit(2);
}

if (!idlePatched) {
  const patch = join(here, "patch-observation-idle.cjs");
  const result = spawnSync(process.execPath, [patch, "--package", pkg, "--apply"], {
    stdio: "inherit",
  });
  if (result.status !== 0) process.exit(2);
}

if (!executorPatched) {
  const patch = join(here, "patch-observation-executor.cjs");
  const result = spawnSync(process.execPath, [patch, "--package", pkg, "--apply"], {
    stdio: "inherit",
  });
  if (result.status !== 0) process.exit(2);
}

if (!selfOutputPatched) {
  const patch = join(here, "patch-self-output.cjs");
  const result = spawnSync(process.execPath, [patch, "--package", pkg, "--apply"], {
    stdio: "inherit",
  });
  if (result.status !== 0) process.exit(2);
}

if (!observationCurrent) {
  copyFileSync(observationSource, observationModule);
  console.log("observation gateway refreshed from repo");
}

if (!marked) {
  const patch = join(here, "patch-chatting-pet.mjs");
  const result = spawnSync(process.execPath, [patch, "--package", pkg, "--apply"], {
    stdio: "inherit",
  });
  process.exit(result.status === 0 ? 0 : 2);
}

copyFileSync(join(here, "chubby-anchor.mjs"), modulePath);
copyFileSync(ocrSource, ocrPath);
console.log("module refreshed from repo");
console.log("OCR script refreshed from repo");
process.exit(0);
