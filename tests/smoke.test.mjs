import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import ts from "typescript";
import { createHash } from "node:crypto";

const read = (file) => fs.readFileSync(new URL(file, import.meta.url), "utf8");
const html = read("../index.html");
const js = read("../legacy/extracted-v27.js");
const css = read("../src/styles.css");
const legacy = read("../legacy/PINTIG_Web_Application_v27.html");

test("entry document mounts React; React owns the confirmation dialog", () => {
  assert.match(html, /id="root"/);
  assert.match(
    read("../src/components/ConfirmationDialog.tsx"),
    /id="pintigConfirm"/,
  );
  assert.match(html, /src="\/src\/main\.tsx"/);
  assert.match(read("../src/main.tsx"), /import "\.\/styles\.css"/);
});
test("original v27 reference checksum is unchanged", () => {
  const manifest = JSON.parse(read("../docs/SOURCE_MANIFEST.json"));
  assert.equal(
    createHash("sha256")
      .update(
        fs.readFileSync(
          new URL("../legacy/PINTIG_Web_Application_v27.html", import.meta.url),
          "utf8",
        ).replace(/\r\n/g, "\n"),
      )
      .digest("hex"),
    manifest.baseline_sha256,
  );
});
test("full JavaScript from original v27 is preserved", () => {
  const found = legacy.match(/<script>([\s\S]*?)<\/script>/);
  assert.ok(found, "Original inline application source must exist");
  assert.equal(js.trim(), found[1].trim());
});
test("the original CSS rules remain present", () => {
  const baseline = legacy.replace(/\r\n/g, "\n");
  const currentCss = css.replace(/\r\n/g, "\n");
  const blocks = [...baseline.matchAll(/<style\b[^>]*>([\s\S]*?)<\/style>/g)];
  assert.ok(blocks.length > 0);
  for (const [_, ruleblock] of blocks) {
    // The five-tier risk-band update intentionally supersedes this older
    // fallback selector so Moderate and Very Low keep their own label colors.
    const currentRuleblock = ruleblock.replace(
      ".tag:not(.high):not(.veryhigh):not(.low){color:#14555a}",
      ".tag:not(.high):not(.veryhigh):not(.moderate):not(.verylow):not(.low){color:#14555a}",
    );
    let cursor = 0;
    for (const rule of currentRuleblock.split("\n").filter((line) => line.trim())) {
      const position = currentCss.indexOf(rule, cursor);
      assert.notEqual(position, -1, "Missing or reordered a style rule from the baseline");
      cursor = position + rule.length;
    }
  }
  assert.ok(currentCss.includes(".tag.moderate{background:#fff2d9;color:#8a5a00}"));
  assert.ok(currentCss.includes(".tag.verylow{background:#e4f7eb;color:#176b45}"));
});
test("existing modules and major workflows remain in source", () => {
  const current = read("../src/state/permissions.ts");
  for (const moduleName of [
    "Patient Management",
    "New Risk Assessment",
    "Assessment History",
    "Reports",
    "User Accounts",
    "Audit Logs",
    "Maintenance",
    "Help",
    "About",
  ]) {
    assert.ok(current.includes(moduleName), `Missing module: ${moduleName}`);
  }
  for (const procedure of [
    "generateGuidance",
    "simulate",
    "updateLiveFilters",
    "openPintigConfirm",
  ]) {
    assert.ok(js.includes(procedure), `Missing workflow: ${procedure}`);
  }
});
test("React runtime has no HTML replacement or global event handlers", () => {
  const visit = (dir) =>
    fs
      .readdirSync(new URL(dir, import.meta.url), { withFileTypes: true })
      .flatMap((entry) =>
        entry.isDirectory()
          ? visit(dir + "/" + entry.name)
          : /\.tsx?$/.test(entry.name)
            ? [read(dir + "/" + entry.name)]
            : [],
      );
  const runtime = visit("../src").join("\n");
  // Parse JSX rather than lexing its prose as TypeScript keywords.
  // Exact questionnaire text legitimately contains the word "any".
  for (const source of visit("../src")) {
    const tree = ts.createSourceFile("runtime.tsx", source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
    const check = (node) => {
      assert.notEqual(node.kind, ts.SyntaxKind.AnyKeyword, "Avoid explicit any types in runtime code");
      ts.forEachChild(node, check);
    };
    check(tree);
  }
  assert.doesNotMatch(
    runtime,
    /innerHTML|dangerouslySetInnerHTML|document\.addEventListener/,
  );
});
test("the source has no external runtime script dependency", () => {
  assert.doesNotMatch(html, /<script[^>]+https?:\/\//);
  assert.doesNotMatch(html, /<link[^>]+https?:\/\//);
});
