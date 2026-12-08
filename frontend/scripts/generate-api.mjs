import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { writeFile } from "node:fs/promises";
import openapiTS, { astToString } from "openapi-typescript";
import { format, resolveConfig } from "prettier";

const root = fileURLToPath(new URL("../", import.meta.url));
const result = spawnSync(
  "uv",
  ["--project", "..", "run", "--locked", "python", "-m", "backend.openapi"],
  {
    cwd: root,
    encoding: "utf8",
    maxBuffer: 16 * 1024 * 1024,
    windowsHide: true,
  },
);
if (result.error || result.status !== 0) {
  process.stderr.write(result.error?.message || result.stderr);
  process.exit(result.status || 1);
}
const output = new URL("../src/api/schema.d.ts", import.meta.url);
const types = astToString(
  await openapiTS(JSON.parse(result.stdout), { defaultNonNullable: false }),
);
await writeFile(
  output,
  await format(types, {
    ...(await resolveConfig(fileURLToPath(output))),
    filepath: fileURLToPath(output),
  }),
);
process.stdout.write("Generated src/api/schema.d.ts from offline management OpenAPI.\n");
