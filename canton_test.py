"""Same RWA questions on a local Canton 3.4.11 network (5 participant nodes). Controls are written in Daml
(daml/Rwa.daml), so results describe that design. Parties are each hosted on their own node."""
import json, time, datetime, urllib.request, urllib.error, itertools
P = json.load(open("parties.json"))
PORT = {n: 5013 + 10 * i for i, n in enumerate(["issuer", "alice", "bob", "outsider", "auditor"])}
T = "#rwa-note:Rwa:"
seq, log = itertools.count(), []

def call(node, path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT[node]}{path}",
        None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r: return True, json.load(r)
    except urllib.error.HTTPError as e:
        return False, e.read().decode()

def submit(who, command):
    ok, r = call(who, "/v2/commands/submit-and-wait", {"commands": [command], "userId": "t",
                 "commandId": f"c{next(seq)}", "actAs": [P[who]]})
    time.sleep(1.5)
    return ok, r

def create(who, tpl, args):
    ok, r = submit(who, {"CreateCommand": {"templateId": T + tpl, "createArguments": args}}); assert ok, r

def exercise(who, tpl, cid, choice, arg):
    return submit(who, {"ExerciseCommand": {"templateId": T + tpl, "contractId": cid, "choice": choice, "choiceArgument": arg}})

def contracts(party, tpl=None):
    _, end = call(party, "/v2/state/ledger-end")
    ok, rows = call(party, "/v2/state/active-contracts", {"filter": {"filtersByParty": {P[party]: {}}},
                    "verbose": False, "activeAtOffset": end["offset"]})
    assert ok, rows
    ev = [r["contractEntry"]["JsActiveContract"]["createdEvent"] for r in rows]
    return [(e["contractId"], e["createArgument"]) for e in ev if tpl is None or e["templateId"].endswith(":" + tpl)]

def hold(owner, asset):
    return next((c, a) for c, a in contracts("issuer", "Holding") if a["owner"] == P[owner] and a["asset"] == asset)

def bal(owner, asset):
    return sum(float(a["amount"]) for _, a in contracts("issuer", "Holding") if a["owner"] == P[owner] and a["asset"] == asset)

def record(label, ok, detail, expect):
    log.append({"step": label, "expected": "success" if expect else "rejected", "got": "success" if ok else "rejected", "reason": detail})
    print(f"{'OK  ' if ok == expect else 'DIFF'} {label}: {'success' if ok else 'rejected - ' + detail}")

def why(r):
    for m in ("recipient not approved", "sender is frozen", "recipient is frozen", "requires authorizers", "DAML_AUTHORIZATION_ERROR", "Assertion"):
        if m in str(r): return m
    return str(r)[:140]

approved, frozen, register = ["alice", "bob"], [], None
def set_register():
    global register
    if register: ok, r = exercise("issuer", "Register", register, "Archive", {}); assert ok, r
    create("issuer", "Register", {"issuer": P["issuer"], "approved": [P[a] for a in approved], "frozen": [P[f] for f in frozen]})
    register = contracts("issuer", "Register")[0][0]

def issue(owner, asset, qty):
    create("issuer", "Holding", {"issuer": P["issuer"], "owner": P[owner], "asset": asset, "amount": str(qty), "auditors": []})

def transfer(label, src, dst, qty, expect):
    create(src, "TransferRequest", {"owner": P[src], "issuer": P["issuer"], "holding": hold(src, "BOND")[0], "to": P[dst], "qty": str(qty)})
    cid = contracts("issuer", "TransferRequest")[-1][0]
    ok, r = exercise("issuer", "TransferRequest", cid, "Execute", {"register": register})
    record(label, ok, "" if ok else why(r), expect)
    if not ok: exercise("issuer", "TransferRequest", cid, "Archive", {}) if False else None

def seen(node):
    return sorted((a["asset"], float(a["amount"]), a["owner"].split("::")[0]) for _, a in contracts(node, "Holding"))

set_register(); issue("alice", "BOND", 100); issue("bob", "CASH", 1000)
transfer("alice -> outsider (not approved)", "alice", "outsider", 10, False)
transfer("alice -> bob (approved)", "alice", "bob", 10, True)
frozen = ["alice"]; set_register()
transfer("frozen alice -> bob", "alice", "bob", 10, False)
cid = hold("alice", "BOND")[0]
ok, r = exercise("alice", "Holding", cid, "Move", {"to": P["outsider"], "qty": "1"})
record("frozen alice moves her holding directly, without the issuer", ok, "" if ok else why(r), False)
ok, r = exercise("issuer", "Holding", cid, "Move", {"to": P["issuer"], "qty": "50"})
record("issuer takes 50 back from frozen alice", ok, "" if ok else why(r), True)
frozen = []; set_register()

print("\n== Delivery versus payment ==")
def dvp(label, bond_qty, price, expect):
    bond, cash = hold("alice", "BOND")[0], hold("bob", "CASH")[0]
    create("alice", "DvpProposal", {"seller": P["alice"], "buyer": P["bob"], "issuer": P["issuer"], "bond": bond, "bondQty": str(bond_qty), "price": str(price)})
    pid = contracts("bob", "DvpProposal")[-1][0]
    ok, r = exercise("bob", "DvpProposal", pid, "Accept", {"cash": cash}); assert ok, r
    did = contracts("issuer", "Dvp")[-1][0]
    before = (bal("alice", "BOND"), bal("bob", "CASH"))
    ok, r = exercise("issuer", "Dvp", did, "Settle", {"register": register})
    record(label, ok, "" if ok else why(r), expect)
    print(f"      (alice BOND, bob CASH) before {before} after {(bal('alice', 'BOND'), bal('bob', 'CASH'))}")

dvp("DvP where the buyer lacks cash (price 5000)", 10, 5000, False)
dvp("DvP with enough cash (price 200)", 10, 200, True)

frozen = ["alice"]; set_register()
dvp("DvP with frozen seller", 10, 100, False)
frozen = []; approved = ["alice"]; set_register()   # bob (the buyer) removed from the approved list
dvp("DvP with a buyer who is not approved", 10, 100, False)
approved = ["alice", "bob"]; set_register()

print("\n== Who can see what (each asked from its own node) ==")
views = {n: seen(n) for n in PORT}
for n, v in views.items(): print(f"  {n:8} {v}")
ok, r = exercise("issuer", "Holding", hold("alice", "BOND")[0], "ShowTo", {"auditor": P["auditor"]}); assert ok, r
time.sleep(3)
views["auditor_after_grant"] = seen("auditor")
print("  auditor after being added to one holding:", views["auditor_after_grant"])
json.dump({"network": "local Canton 3.4.11, in-memory storage", "time_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
           "steps": log, "views": views}, open("canton_results.json", "w"), indent=1)
