import {loadPyodide} from "pyodide";
import fs from "node:fs";
import path from "node:path";
import {fileURLToPath} from "node:url";
import assert from "node:assert/strict";
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),"../dist/python");
const py=await loadPyodide();
await py.loadPackage(["numpy","scipy"]);
function put(dir,rel=""){
  for(const entry of fs.readdirSync(dir,{withFileTypes:true})){
    const p=path.join(dir,entry.name), target="/tour-ops/"+rel+entry.name;
    if(entry.isDirectory()){py.FS.mkdirTree(target);put(p,rel+entry.name+"/");}
    else py.FS.writeFile(target,fs.readFileSync(p));
  }
}
py.FS.mkdirTree("/tour-ops");put(root);
py.runPython("import sys\nsys.path.insert(0, '/tour-ops')\nfrom browser_bridge import browser_initialize, browser_request");
const init=py.globals.get("browser_initialize"), req=py.globals.get("browser_request");
const call=(action,b={})=>JSON.parse(req(action,JSON.stringify(b)));
let s=JSON.parse(init(""));
assert.equal(s.data.bookings.length,5);
s=call("recover",{absent:[],blocked:[]});assert.equal(s.draft.impact.bookings_served,5);
s=call("recover",{absent:["Hana"],blocked:["outdoor"]});assert.equal(s.draft.impact.bookings_served,3);assert.equal(s.draft.consent_required.length,2);
console.log("Baseline 5/5, rain + Hana 3/5 confirmed and 5/5 conditional");
s=call("consent",{booking:"B101",variant:"museum",evidence:"synthetic test consent",approved:true});assert.equal(s.draft.impact.bookings_served,4);
assert.throws(()=>call("publish",{}),/acknowledge unresolved/);s=call("publish",{acknowledge:true});assert.equal(s.published.plan.impact.bookings_served,4);
s=JSON.parse(init(JSON.stringify(s)));assert.equal(s.published.plan.impact.bookings_served,4);
s=call("consent",{booking:"B102",variant:"craft",evidence:"synthetic consent",approved:true});assert.equal(s.draft.impact.bookings_served,5);assert.equal(s.published.stale,true);
console.log("Specific consent raises 3→4→5 bookings; unresolved acknowledgement, state restore and stale snapshots verified");
s=call("reset");assert.equal(s.draft,null);assert.equal(s.audit.length,0);
s=call("clock",{clock:"2027-01-08T09:30:00+09:00"});assert.ok(s.draft.operations.alerts.length);
s=call("event",{event:"customer_delayed",booking:"B101",at:"2027-01-08T09:30:00+09:00",eta:"2027-01-08T10:30:00+09:00"});const alt=s.draft.consent_required.find(a=>a.booking==="B101");assert.ok(alt);assert.ok(s.draft.unserved.includes("B101"));
s=call("consent",{booking:"B101",variant:alt.id,evidence:"fictional generated variant consent",approved:true});assert.ok(s.draft.assignments.some(a=>a.booking==="B101"));console.log("Live clock + customer delay + specific generated variant consent verified");
const result=py.runPython(`import unittest,os
os.chdir('/tour-ops')
all_tests=unittest.defaultTestLoader.discover('tests')
def iter_tests(group):
    for test in group:
        if isinstance(test, unittest.TestSuite):
            yield from iter_tests(test)
        else:
            yield test
tests=list(iter_tests(all_tests))
skipped=[test for test in tests if test.id()=='test_quality.TestAudit.test_cli_refuses_overwrite']
assert len(tests)==28 and len(skipped)==1
print("Browser-inapplicable CLI subprocess test excluded: "+skipped[0].id())
suite=unittest.TestSuite(test for test in tests if test not in skipped)
r=unittest.TextTestRunner(verbosity=1).run(suite)
str((r.testsRun, len(r.failures), len(r.errors), r.wasSuccessful(), len(skipped)))`);
console.log("WebAssembly unittest suite:",result);assert.equal(result,"(27, 0, 0, True, 1)");
