// Runs a Python program inside Pyodide, in Node. Called by tools/site/engine.py:
//   node engine_compile.mjs FOLDER_OF_PYODIDE WORK_FOLDER PROGRAM.py
// The program sees the work folder as /work. Nothing is downloaded.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [pyodide, work, program] = process.argv.slice(2).map((p) => resolve(p));
const { loadPyodide } = await import(pathToFileURL(`${pyodide}/pyodide.mjs`));
const python = await loadPyodide({ indexURL: `${pyodide}/`, lockFileContents: { info: JSON.parse(readFileSync(`${pyodide}/pyodide-lock.json`, "utf8")).info, packages: {} }, packageBaseUrl: `${pyodide}/`, env: { PYTHONHASHSEED: "0" } });          // the same sources give the same bytes, so a browser keeps what it has
python.mountNodeFS("/work", work);
await python.runPythonAsync(readFileSync(program, "utf8"));
process.exit(0);          // Pyodide keeps Node awake
