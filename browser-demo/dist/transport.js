/* Browser-local JSON RPC transport for the same Dispatcher interface. */
(() => {
  const KEY="tourops-v3-browser-session-1";
  let counter=0, worker=null, initialization=null;
  const pending=new Map();
  const showStatus=(message)=>{const el=document.getElementById("engineStatus");if(el)el.textContent=message};
  const showStorage=(message)=>{const el=document.getElementById("storageStatus");if(el)el.textContent=message};
  function readSnapshot(){
    try {return sessionStorage.getItem(KEY) || ""} catch(_) {return ""}
  }
  function saveSnapshot(state){
    try {sessionStorage.setItem(KEY,JSON.stringify(state));showStorage("Simulation saved in this browser tab; no information is sent to a booking system.")} catch(_) {showStorage("Browser storage unavailable. The simulation remains in memory until this page is closed.")}
  }
  function setupWorker(){
    worker=new Worker(new URL("worker.js",document.baseURI));
    worker.onmessage=({data})=>{
      if(data.type==="status"){showStatus(data.message);return}
      const p=pending.get(data.id);
      if(!p)return;
      pending.delete(data.id);
      if(data.ok)p.resolve(data.result);else p.reject(Error(data.error||"Solver request failed."));
    };
    worker.onerror=(evt)=>{
      const message="Could not load the browser solver. Reload and check your connection.";
      for(const p of pending.values())p.reject(Error(message));
      pending.clear();showStatus(message);
    };
  }
  function rpc(action,payload,snapshot){
    return new Promise((resolve,reject)=>{
      const id=++counter;
      pending.set(id,{resolve,reject});
      worker.postMessage({id,action,payload,snapshot});
    });
  }
  function initialize(){
    if(!initialization){
      setupWorker();
      initialization=rpc("init",null,readSnapshot()).then(state=>{
        showStatus("Ready • Original Python Dispatcher + SciPy MILP • browser simulation");
        saveSnapshot(state);return state;
      }).catch(error=>{
        showStatus("Browser solver failed to initialize. Reload this page to retry.");
        throw error;
      });
    }
    return initialization;
  }
  window.tourOpsRequest=async(action,payload)=>{
    const state=await initialize();
    if(action==="state" && counter===1)return state;
    const result=await rpc(action,payload);
    saveSnapshot(result);return result;
  };
})();
