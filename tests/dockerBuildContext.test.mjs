import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import ts from "typescript";

const root = path.resolve(import.meta.dirname, "..");
const tracked = execFileSync("git", ["ls-files", "-z"], { cwd: root, encoding: "utf8" }).split("\0").filter(Boolean);
const rules = fs.readFileSync(path.join(root, ".dockerignore"), "utf8").split(/\r?\n/).map(x => x.trim()).filter(x => x && !x.startsWith("#"));

// Matcher for the literal, *, ** and directory rules used by this repository.
// Check ancestors too: excluding a directory excludes its complete subtree.
export function included(file) {
  const pieces = file.split("/");
  const ancestors = pieces.map((_, i) => pieces.slice(0, i + 1).join("/"));
  let keep = true;
  for (const rule of rules) {
    const negate = rule.startsWith("!");
    const pattern = (negate ? rule.slice(1) : rule).replace(/^\/+|\/+$/g, "");
    if (ancestors.some(p => path.posix.matchesGlob(p, pattern))) keep = negate;
  }
  return keep;
}

test("Docker context contains the committed questionnaire and all build inputs", () => {
  assert.ok(tracked.includes("src/data/ipaq27.json"));
  assert.ok(included("src/data/ipaq27.json"));
  const required = tracked.filter(p => /^(src\/|public\/|backend\/(app|deployment|migrations)\/)/.test(p));
  required.push("package.json", "package-lock.json", "index.html", "tsconfig.json", "vite.config.ts", "backend/requirements.txt", "alembic.ini", "docker-entrypoint.sh");
  for (const file of required) {
    assert.ok(tracked.includes(file), `Untracked Docker input: ${file}`);
    assert.ok(included(file), `Excluded Docker input: ${file}`);
    assert.ok(fs.existsSync(path.join(root, file)), `Missing Docker input: ${file}`);
  }
});

test("relative frontend imports resolve to committed files with exact Linux case", () => {
  const files = new Set(tracked);
  for (const file of tracked.filter(p => /^src\/.*\.tsx?$/.test(p))) {
    const text = fs.readFileSync(path.join(root, file), "utf8");
    const imports = ts.preProcessFile(text, true, true).importedFiles;
    for (const { fileName } of imports.filter(x => x.fileName.startsWith("."))) {
      const base = path.posix.normalize(path.posix.join(path.posix.dirname(file), fileName));
      const candidates = [base, ...[".ts", ".tsx", ".js", ".json", "/index.ts", "/index.tsx"].map(s => base + s)];
      const resolved = candidates.find(p => files.has(p));
      assert.ok(resolved, `Missing or case-mismatched import in ${file}: ${fileName}`);
      assert.ok(included(resolved), `Docker excludes import: ${resolved}`);
    }
  }
});

test("Docker still excludes secrets, datasets, dumps and model artifacts", () => {
  for (const file of [".env", ".env.render.staging", ".env.docker", ".git/config", "data/private.json", "src/data/private.json", "backend/data/private.json", "datasets/private.json", "research-data/private.json", "models/private.json", "analysis/private.json", "private.rds", "private.RDS", "private.rds.part000", "private.parquet", "private.sql", "private.dump", "private.sqlite", "private.csv", "private.xlsx"]) {
    assert.equal(included(file), false, `Protected file entered Docker context: ${file}`);
  }
});
