// Regenerate lib/api-types.ts from the FastAPI app's OpenAPI schema (no running server needed).
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";

const root = join(import.meta.dirname, "..", "..");
const python = [join(root, ".venv", "Scripts", "python.exe"), join(root, ".venv", "bin", "python")].find(existsSync);
if (!python) throw new Error("No .venv found at the repo root; create it first (see README).");
execFileSync(python, ["-c", "import json;from ascend.api.main import app;json.dump(app.openapi(),open('web/openapi.json','w'),indent=1)"],
  { cwd: root, stdio: ["ignore", "ignore", "inherit"] });
execFileSync("npx", ["openapi-typescript", "openapi.json", "-o", "lib/api-types.ts"],
  { cwd: join(root, "web"), stdio: "inherit", shell: true });
