#!/usr/bin/env python3
# Node settings for a restricted container: lower fd limit, no low-disk shutdown, upgrade fields the CLI omits.
import base64, json, os, sys
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "avalanchego-v1.14.0/avalanchego")
args = sys.argv[1:]
cfg = args[args.index("--config-file") + 1] if "--config-file" in args else None
if cfg:
    f = json.load(open(cfg))
    if "upgrade-file-content" in f:
        u = json.loads(base64.b64decode(f["upgrade-file-content"]))
        for k in ("fortunaTime", "graniteTime"): u.setdefault(k, "2020-12-05T05:00:00Z")
        u.setdefault("graniteEpochDuration", 30000000000)
        f["upgrade-file-content"] = base64.b64encode(json.dumps(u).encode()).decode()
    f.update({"fd-limit": "20000", "system-tracker-disk-required-available-space-percentage": "0",
              "system-tracker-disk-warning-available-space-percentage": "0"})
    json.dump(f, open(cfg, "w"))
elif "--version" not in args:
    args = args + ["--fd-limit=20000"]
os.execv(BIN, [BIN] + args)
