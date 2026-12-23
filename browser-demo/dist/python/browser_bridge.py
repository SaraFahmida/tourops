"""Browser adapter: the unmodified Dispatcher performs every action and solve."""
import json
import tempfile
from pathlib import Path
from dispatch import Dispatcher

_directory = None
_dispatcher = None

def browser_initialize(snapshot_json):
    global _dispatcher, _directory
    restored = None
    if snapshot_json:
        restored = json.loads(snapshot_json)
        if not isinstance(restored, dict) or not isinstance(restored.get("data"), dict) or not isinstance(restored.get("audit"), list):
            raise ValueError("Invalid local simulation snapshot; reset the demo")
    # A fresh path prevents stale virtual-filesystem entries after atomic OS replacement.
    previous = _directory
    _directory = tempfile.TemporaryDirectory(prefix="tour-ops-browser-", ignore_cleanup_errors=True)
    state_path = Path(_directory.name) / "state.json"
    if restored is not None:
        state_path.write_text(snapshot_json, encoding="utf-8")
    _dispatcher = Dispatcher(state_path)
    if previous is not None:
        previous.cleanup()
    return json.dumps(_dispatcher.state, ensure_ascii=False)

def browser_request(action, payload_json):
    if _dispatcher is None:
        raise RuntimeError("Solver is not initialized")
    if action == "state":
        result = _dispatcher.state
    elif action == "reset":
        return browser_initialize("")
    else:
        result = _dispatcher.action(action, json.loads(payload_json))
    return json.dumps(result, ensure_ascii=False)
