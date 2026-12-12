#!/usr/bin/env node
// Enforces the frontend file-naming convention (docs/design-system.md):
// - Next reserved route files keep their lowercase names.
// - Every other .tsx module is PascalCase (it renders a component).
// - Non-component modules under libs/ and type/ are camelCase.
// - Route folders are lowercase (the legacy `Pages/` tree is exempt).
import { readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const root = join(process.cwd(), "app");
const RESERVED = new Set([
  "page",
  "layout",
  "error",
  "loading",
  "not-found",
  "global-error",
  "template",
  "route",
  "default",
]);
const PASCAL = /^[A-Z][A-Za-z0-9]*\.tsx$/;
const CAMEL = /^[a-z][A-Za-z0-9]*(\.test)?\.ts$/;
const violations = [];

function walk(dir) {
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) {
      if (entry !== "node_modules" && entry !== ".next") walk(full);
      continue;
    }
    const rel = relative(root, full);
    const base = entry.replace(/\.(tsx|ts)$/, "");
    if (entry.endsWith(".tsx")) {
      if (RESERVED.has(base)) continue;
      if (!PASCAL.test(entry)) violations.push(`${rel}: component modules must be PascalCase`);
    } else if (entry.endsWith(".ts")) {
      if (entry === "index.ts") continue;
      const underModuleDir = /^(libs|type)\//.test(rel);
      if (underModuleDir && !CAMEL.test(entry)) {
        violations.push(`${rel}: modules under libs/type must be camelCase`);
      }
    }
  }
}

walk(root);

if (violations.length) {
  console.error("Filename convention violations:\n" + violations.map((v) => `  - ${v}`).join("\n"));
  process.exit(1);
}
console.log("Filename conventions OK.");
