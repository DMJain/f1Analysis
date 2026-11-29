// Fails the site build if site code imports anything outside the site folder (the admin, the pipeline) — ADR 0002.
// Workspace packages (@f1/ui) and npm packages come in through node_modules and are allowed.
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(process.argv[2] ?? dirname(dirname(fileURLToPath(import.meta.url))));
const SKIP = new Set(["node_modules", ".next", "out", "data", "test"]);
const SPEC = /(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\s*\(\s*)["']([^"']+)["']/g;
const FORBIDDEN = /(^|\/)(admin|pipeline|f1pipeline)(\/|$)/; // also a folder of that name: no admin or pipeline code in the site

function* files(dir) {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    if (e.isDirectory()) {
      if (!SKIP.has(e.name)) yield* files(join(dir, e.name));
    } else if (/\.(m?[jt]sx?|cjs)$/.test(e.name)) yield join(dir, e.name);
  }
}

const bad = [];
for (const file of files(root)) {
  for (const [, spec] of readFileSync(file, "utf-8").matchAll(SPEC)) {
    const escapes = spec.startsWith(".") && relative(root, resolve(dirname(file), spec)).startsWith("..");
    if (escapes || FORBIDDEN.test(spec) || /^[A-Za-z]:[\\/]|^\//.test(spec)) bad.push(`${relative(root, file)}: ${spec}`);
  }
}
if (bad.length) {
  console.error(`The site must not import the admin, the pipeline or anything outside site/:\n  ${bad.join("\n  ")}`);
  process.exit(1);
}
