"""Same RWA questions on a local Avalanche L1 (Transaction AllowList on). Part A: network control only.
Part B: the same official ERC-3643 contracts used on the Ethereum test, deployed on this L1."""
import json, re, datetime
from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware
from eth_abi import encode

url = re.search(r"http://127\.0\.0\.1:965[02]/ext/bc/\w+/rpc", open("deploy.log").read()).group(0)
w3 = Web3(Web3.HTTPProvider(url)); w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
node2 = Web3(Web3.HTTPProvider(url.replace(":9650", ":9652") if ":9650" in url else url.replace(":9652", ":9650")))
K = {n: w3.eth.account.from_key(k) for n, k in json.load(open("keys.json")).items()}
issuer, alice, bob, mallory = (K[n] for n in ("issuer", "alice", "bob", "mallory"))
LIST = "0x0200000000000000000000000000000000000002"
log = []

def raw(who, tx):
    tx.update({"from": who.address, "nonce": w3.eth.get_transaction_count(who.address), "chainId": 77777,
               "gas": 6_000_000 if not tx.get("to") else 1_000_000, "gasPrice": w3.eth.gas_price * 3})
    h = w3.eth.send_raw_transaction(who.sign_transaction(tx).raw_transaction)
    return w3.eth.wait_for_transaction_receipt(h, timeout=60)

def send(fn, who): return raw(who, {"to": fn.address, "data": fn._encode_transaction_data()})

def step(label, who, tx, expect_ok):
    reason = ""
    try:
        r = raw(who, tx); ok = r.status == 1
        if not ok: reason = "reverted"
    except Exception as e:
        ok, reason = False, str(e)[:90]
    log.append({"step": label, "expected": "success" if expect_ok else "rejected", "got": "success" if ok else "rejected", "reason": reason})
    print(f"{'OK  ' if ok == expect_ok else 'DIFF'} {label}: {'success' if ok else 'rejected - ' + reason}")

def call(fn): return {"to": fn.address, "data": fn._encode_transaction_data()}
def setrole(sig, who):
    return {"to": LIST, "data": w3.keccak(text=sig)[:4] + encode(["address"], [who.address])}

for who in (alice, bob):
    assert raw(issuer, setrole("setEnabled(address)", who)).status == 1
a = json.load(open("plain.json"))["contracts"]["Plain.sol:Plain"]
C = w3.eth.contract(abi=a["abi"], bytecode=a["bin"])
r = raw(issuer, {"data": C.constructor(alice.address, 100).data_in_transaction})
p = w3.eth.contract(address=r.contractAddress, abi=a["abi"]).functions

print("== A. network allow list only, plain token ==")
step("unlisted mallory sends a transaction", mallory, call(p.transfer(bob.address, 1)), False)
step("alice -> mallory (unlisted recipient)", alice, call(p.transfer(mallory.address, 10)), True)
step("alice approves bob for 50", alice, call(p.approve(bob.address, 50)), True)
step("issuer removes alice from the network list", issuer, setrole("setNone(address)", alice), True)
step("removed alice transfers", alice, call(p.transfer(bob.address, 1)), False)
step("bob pulls 50 from removed alice with her earlier approval", bob, call(p.transferFrom(alice.address, bob.address, 50)), True)
step("issuer tries to take alice's tokens (no approval)", issuer, call(p.transferFrom(alice.address, issuer.address, 10)), False)
bal = {n: node2.eth.contract(address=p.balanceOf(alice.address).address, abi=a["abi"]).functions.balanceOf(k.address).call() for n, k in K.items()}
print("Balances read from node 2 without login:", bal)

print("== B. ERC-3643 (T-REX 4.1.6) on the same L1 ==")
step("issuer re-enables alice", issuer, setrole("setEnabled(address)", alice), True)
B = "../ethereum/node_modules/@tokenysolutions/t-rex/artifacts/contracts/"
def deploy(path):
    j = json.load(open(B + path + ".json"))
    r = raw(issuer, {"data": w3.eth.contract(abi=j["abi"], bytecode=j["bytecode"]).constructor().data_in_transaction})
    assert r.status == 1, path
    return w3.eth.contract(address=r.contractAddress, abi=j["abi"])
def ok(fn): assert send(fn, issuer).status == 1, fn.fn_name
ctr = deploy("registry/implementation/ClaimTopicsRegistry.sol/ClaimTopicsRegistry")
tir = deploy("registry/implementation/TrustedIssuersRegistry.sol/TrustedIssuersRegistry")
irs = deploy("registry/implementation/IdentityRegistryStorage.sol/IdentityRegistryStorage")
ir = deploy("registry/implementation/IdentityRegistry.sol/IdentityRegistry")
comp = deploy("compliance/modular/ModularCompliance.sol/ModularCompliance")
token = deploy("token/Token.sol/Token")
for c in (ctr, tir, irs, comp): ok(c.functions.init())
ok(ir.functions.init(tir.address, ctr.address, irs.address)); ok(irs.functions.bindIdentityRegistry(ir.address))
ok(token.functions.init(ir.address, comp.address, "RWA Note", "RWA", 0, "0x" + "0" * 40))
ok(ir.functions.addAgent(issuer.address)); ok(ir.functions.addAgent(token.address)); ok(token.functions.addAgent(issuer.address))
ok(token.functions.unpause())
for i, who in enumerate((issuer, alice, bob), 1):
    ok(ir.functions.registerIdentity(who.address, Web3.to_checksum_address(f"0x{i:040x}"), 360))
f = token.functions; ok(f.mint(alice.address, 100))
step("alice -> mallory (not registered)", alice, call(f.transfer(mallory.address, 10)), False)
step("issuer freezes alice", issuer, call(f.setAddressFrozen(alice.address, True)), True)
step("frozen alice -> bob", alice, call(f.transfer(bob.address, 10)), False)
step("issuer forced-transfers 50 from alice", issuer, call(f.forcedTransfer(alice.address, issuer.address, 50)), True)

json.dump({"network": "local Avalanche L1 (AvalancheGo 1.14.0, Subnet-EVM 0.8.0 with fd-limit constant patched)",
           "time_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "steps": log, "partA_balances": bal},
          open("avax_results.json", "w"), indent=1)
