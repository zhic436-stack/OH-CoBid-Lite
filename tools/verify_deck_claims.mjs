#!/usr/bin/env node
import path from "node:path";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const runtimeNodeModules = process.env.RUNTIME_NODE_MODULES;
if (!runtimeNodeModules) {
  throw new Error("RUNTIME_NODE_MODULES is required.");
}
const runtimeRequire = createRequire(
  path.join(runtimeNodeModules, "artifact-tool-resolve.cjs"),
);
const artifactToolEntry = runtimeRequire.resolve("@oai/artifact-tool");
const { FileBlob, PresentationFile } = await import(
  pathToFileURL(artifactToolEntry).href
);

const deckPath = path.resolve(
  process.argv[2] ??
    "deliverables/OH-CoBid-Lite-答辩草稿-v5.pptx",
);

const required = [
  "900",
  "258",
  "1.000",
  "170",
  "1413.4",
  "L1",
  "L2 / L3 / L4",
  "尚未执行",
];

const forbidden = [
  "L3 已通过",
  "L4 已通过",
  "OpenHarmony 已验证",
  "真实跨设备验证已完成",
];

const presentation = await PresentationFile.importPptx(
  await FileBlob.load(deckPath),
);
const snapshot = await presentation.inspect({
  kind: "slide,textbox,shape,image,table,chart,notes",
  maxChars: 500000,
});
const text = snapshot.ndjson;
const missing = required.filter((value) => !text.includes(value));
const overclaims = forbidden.filter((value) => text.includes(value));
const report = {
  deckPath,
  passed: missing.length === 0 && overclaims.length === 0,
  missing_required_claims: missing,
  forbidden_overclaims: overclaims,
};
console.log(JSON.stringify(report, null, 2));
if (!report.passed) {
  process.exitCode = 1;
}
