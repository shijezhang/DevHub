#!/usr/bin/env node
/**
 * Static architecture checks for the frontend.
 *
 * These are intentionally dependency-free: the rule set is small, runs in
 * milliseconds, and is called from `npm run build` so drift fails the build.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const srcDir = path.join(root, "src");

const violations = [];

function walk(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full);
    else if (/\.(ts|tsx)$/.test(entry.name)) check(full);
  }
}

function rel(file) {
  return path.relative(root, file).replaceAll(path.sep, "/");
}

function importsOf(source) {
  return [...source.matchAll(/from\s+"([^"]+)"/g)].map((match) => match[1]);
}

const EVENT_NAMES = [
  "metrics.update",
  "system.network_updated",
  "service.status_changed",
  "service.event_created",
  "service.updated",
  "service.deleted",
  "port.snapshot_updated",
  "discovery.candidate_added",
  "discovery.candidate_removed",
];

function check(file) {
  const name = rel(file);
  const source = fs.readFileSync(file, "utf8");
  const imports = importsOf(source);

  if (source.includes("fetch(") && name !== "src/api/client.ts") {
    violations.push(`${name}: fetch() is only allowed in src/api/client.ts`);
  }
  if (source.includes("new WebSocket") && name !== "src/context/DevHubContext.tsx") {
    violations.push(
      `${name}: WebSocket is only allowed in src/context/DevHubContext.tsx`,
    );
  }
  if (/@ts-(ignore|nocheck)/.test(source)) {
    violations.push(`${name}: @ts-ignore/@ts-nocheck is not allowed`);
  }

  if (name === "src/api/types.ts" && imports.length > 0) {
    violations.push(`${name}: the API contract file must not import modules`);
  }

  if (name.startsWith("src/lib/")) {
    for (const target of imports) {
      if (
        target.startsWith("@/api/client") ||
        target.startsWith("@/context") ||
        target.startsWith("@/components") ||
        target.startsWith("@/features")
      ) {
        violations.push(`${name}: lib must not depend on ${target}`);
      }
    }
  }

  if (name.startsWith("src/components/ui/")) {
    for (const target of imports) {
      if (
        target.startsWith("@/api") ||
        target.startsWith("@/context") ||
        target.startsWith("@/features")
      ) {
        violations.push(`${name}: UI primitives must not depend on ${target}`);
      }
    }
  }

  if (name !== "src/api/events.ts") {
    for (const eventName of EVENT_NAMES) {
      if (source.includes(`"${eventName}"`)) {
        violations.push(`${name}: use REALTIME_EVENTS instead of "${eventName}"`);
      }
    }
  }
}

walk(srcDir);

if (violations.length) {
  console.error("Architecture violations:\n" + violations.join("\n"));
  process.exit(1);
}
console.log("Frontend architecture checks passed.");
