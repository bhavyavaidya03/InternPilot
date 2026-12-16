import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, "..");
const wasmDir = path.join(frontendRoot, "node_modules", "@next", "swc-wasm-nodejs");
const nextBin = path.join(frontendRoot, "node_modules", "next", "dist", "bin", "next");

const env = { ...process.env };
if (!env.NEXT_TEST_WASM_DIR && fs.existsSync(path.join(wasmDir, "wasm.js"))) {
  env.NEXT_TEST_WASM_DIR = wasmDir;
}

const args = process.argv.slice(2);
const result = spawnSync(process.execPath, [nextBin, ...args], {
  cwd: frontendRoot,
  env,
  stdio: "inherit",
});

process.exit(result.status ?? 1);
