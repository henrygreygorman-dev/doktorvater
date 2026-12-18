// Runs the Python engine (via Pyodide) off the page's main thread, so the page never freezes.
// Messages in:  {id, op, args}   where op is a WebGame method (new, load, save, view, person, tick, command, advance, meta)
// Messages out: {id, ok, result} | {id, ok: false, error} | {status: "..."} while loading
"use strict";

const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/";
let game = null;

const ready = (async () => {
  postMessage({ status: "Loading Python…" });
  importScripts(PYODIDE + "pyodide.js");
  const py = await loadPyodide({ indexURL: PYODIDE });
  postMessage({ status: "Loading packages…" });
  await py.loadPackage(["pydantic", "pyyaml"]);
  postMessage({ status: "Loading the game…" });
  const res = await fetch("engine.zip", { cache: "no-store" });
  if (!res.ok) throw new Error(`engine.zip: ${res.status}`);
  py.unpackArchive(await res.arrayBuffer(), "zip", { extractDir: "/home/pyodide/app" });
  py.runPython(`
import sys
sys.path.insert(0, "/home/pyodide/app")
from doktorvater.web.bridge import WebGame
game = WebGame()
`);
  game = py.globals.get("game");
  postMessage({ status: "ready" });
})();

ready.catch((err) => postMessage({ status: "failed", error: String((err && err.message) || err) }));

function pythonError(err) {
  // A PythonError's message is the whole traceback; the last line says what went wrong.
  const text = String((err && err.message) || err).trim();
  const lines = text.split("\n").filter((l) => l.trim());
  return lines[lines.length - 1] || text;
}

onmessage = async (e) => {
  const { id, op, args } = e.data;
  try {
    await ready;
    const result = game[op](...(args || []));
    postMessage({ id, ok: true, result });
  } catch (err) {
    postMessage({ id, ok: false, error: pythonError(err) });
  }
};
