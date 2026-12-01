import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const api = new URL("/openapi.json", process.env.API_URL || "http://localhost:8000");
const cli = new URL("./bin/cli.js", import.meta.resolve("openapi-typescript/package.json"));
const result = spawnSync(process.execPath, [fileURLToPath(cli), api.href, "-o", "src/lib/api-types.ts"], { stdio: "inherit" });
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
