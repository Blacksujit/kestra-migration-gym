"""One-off: list plugin types in a Kestra image and try one shell script task. Not part of the gym."""
import json
import sys
import threading
from http.server import ThreadingHTTPServer

from kmgym import probe

probe.wait_ready()
status, plugins = probe.call("GET", "/plugins")
types = sorted({c for p in (plugins if isinstance(plugins, list) else [])
                for k in ("tasks", "triggers", "conditions", "taskRunners")
                for c in (x if isinstance(x, str) else x.get("cls", "") for x in p.get(k) or [])})
server = ThreadingHTTPServer(("0.0.0.0", 9000), probe.Recorder)
threading.Thread(target=server.serve_forever, daemon=True).start()
shell = """id: x
namespace: gym
tasks:
  - id: sh
    type: io.kestra.plugin.scripts.shell.Commands
    commands: ["echo hi"]
  - id: done
    type: io.kestra.plugin.core.http.Request
    uri: "http://localhost:9000/e?m=done"
"""
result = {"plugins_status": status, "types": types, "shell_run": probe.run(shell, "shellcheck")}
json.dump(result, open(sys.argv[1], "w"), indent=1)
print(status, len(types), json.dumps(result["shell_run"])[:2000])
