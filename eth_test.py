"""RWA issuer controls with the official ERC-3643 (T-REX 4.1.6) contracts on a local anvil chain.
Simplification: no claim topics are configured, so 'verified' means 'registered by the issuer's agent'."""
import json, datetime
from web3 import Web3

w3 = Web3(Web3.HTTPProvider("http://127.0.0.1:8599"))
issuer, alice, bob, mallory = w3.eth.accounts[:4]
B = "node_modules/@tokenysolutions/t-rex/artifacts/contracts/"
log = []

def deploy(path):
    a = json.load(open(B + path + ".json"))
    h = w3.eth.contract(abi=a["abi"], bytecode=a["bytecode"]).constructor().transact({"from": issuer})
    return w3.eth.contract(address=w3.eth.wait_for_transaction_receipt(h).contractAddress, abi=a["abi"])

def send(fn, who=issuer):
    r = w3.eth.wait_for_transaction_receipt(fn.transact({"from": who, "gas": 2_000_000}))
    return r

def step(label, fn, who, expect_ok):
    reason = ""
    try: fn.call({"from": who})
    except Exception as e: reason = str(getattr(e, "message", e))[:80]
    r = send(fn, who)
    ok = r.status == 1
    log.append({"step": label, "expected": "success" if expect_ok else "rejected",
                "got": "success" if ok else "rejected", "reason": reason, "gas": r.gasUsed})
    print(f"{'OK  ' if ok == expect_ok else 'DIFF'} {label}: {'success' if ok else 'rejected ' + reason} (gas {r.gasUsed})")

ctr = deploy("registry/implementation/ClaimTopicsRegistry.sol/ClaimTopicsRegistry")
tir = deploy("registry/implementation/TrustedIssuersRegistry.sol/TrustedIssuersRegistry")
irs = deploy("registry/implementation/IdentityRegistryStorage.sol/IdentityRegistryStorage")
ir = deploy("registry/implementation/IdentityRegistry.sol/IdentityRegistry")
comp = deploy("compliance/modular/ModularCompliance.sol/ModularCompliance")
token = deploy("token/Token.sol/Token")
for c in (ctr, tir, irs, comp): send(c.functions.init())
send(ir.functions.init(tir.address, ctr.address, irs.address))
send(irs.functions.bindIdentityRegistry(ir.address))
send(token.functions.init(ir.address, comp.address, "RWA Note", "RWA", 0, "0x" + "0" * 40))
send(ir.functions.addAgent(issuer)); send(ir.functions.addAgent(token.address)); send(token.functions.addAgent(issuer))
send(token.functions.unpause())
for i, who in enumerate((issuer, alice, bob), 1):   # mallory is never registered
    send(ir.functions.registerIdentity(who, Web3.to_checksum_address(f"0x{i:040x}"), 360))

f = token.functions
step("issue 100 to alice", f.mint(alice, 100), issuer, True)
step("alice -> mallory (not approved)", f.transfer(mallory, 10), alice, False)
step("alice -> bob (approved)", f.transfer(bob, 10), alice, True)
step("bob (not an agent) tries to freeze alice", f.setAddressFrozen(alice, True), bob, False)
step("issuer freezes alice", f.setAddressFrozen(alice, True), issuer, True)
step("frozen alice -> bob", f.transfer(bob, 10), alice, False)
step("issuer forced-transfers 50 back from alice", f.forcedTransfer(alice, issuer, 50), issuer, True)

bal = {n: f.balanceOf(a).call({"from": mallory}) for n, a in [("alice", alice), ("bob", bob), ("mallory", mallory)]}
print("Balances read by an unapproved account:", bal)
json.dump({"network": "local anvil (Ethereum EVM)", "package": "@tokenysolutions/t-rex@4.1.6",
           "time_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "steps": log, "balances": bal},
          open("eth_results.json", "w"), indent=1)
