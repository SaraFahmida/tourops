/* TourOps v3: unchanged Python engine, in a dedicated browser worker. */
const PYODIDE_VERSION = "0.27.7";
const INDEX_URL = "https://cdn.jsdelivr.net/pyodide/v" + PYODIDE_VERSION + "/full/";
let runtime, initFunction, requestFunction, ready;
let queue = Promise.resolve();
const status = message => self.postMessage({ type: "status", message });
const pythonFiles = ["tour_ops.py","live_ops.py","dispatch.py","booking_quality.py","browser_bridge.py","examples/tours.json","examples/bookings.csv"];
async function initializeRuntime() {
  status("Loading pinned browser Python runtime… (first visit may download about 35 MB)");
  importScripts(INDEX_URL + "pyodide.js");
  runtime = await loadPyodide({ indexURL: INDEX_URL });
  status("Loading NumPy and SciPy's mixed-integer optimizer…");
  await runtime.loadPackage(["numpy", "scipy"]);
  runtime.FS.mkdirTree("/tour-ops/examples");
  status("Loading fictional tour manifest and original Python source…");
  await Promise.all(pythonFiles.map(async path => {
    const response = await fetch(new URL("python/" + path, self.location.href));
    if (!response.ok) throw Error("Could not load solver file: " + path);
    runtime.FS.writeFile("/tour-ops/" + path, new Uint8Array(await response.arrayBuffer()));
  }));
  runtime.runPython("import sys\nsys.path.insert(0, '/tour-ops')\nfrom browser_bridge import browser_initialize, browser_request");
  initFunction = runtime.globals.get("browser_initialize");
  requestFunction = runtime.globals.get("browser_request");
}
async function processRequest({id, action, payload, snapshot}) {
  try {
    if (!ready) ready = initializeRuntime();
    await ready;
    let result;
    if (action === "init") {
      result = initFunction(snapshot || "");
    } else {
      result = requestFunction(action, JSON.stringify(payload || {}));
    }
    self.postMessage({id, ok:true, result: JSON.parse(result)});
  } catch(error) {
    self.postMessage({id, ok:false, error: String(error?.message || error)});
  }
}
self.onmessage = ({data}) => {
  queue = queue.then(() => processRequest(data)).catch(error => {
    self.postMessage({id:data.id, ok:false, error:String(error?.message || error)});
  });
};
