"""DvP: ERC-3643 bond (T-REX 4.1.6) against a plain cash token. Usage: python3 dvp_evm.py eth|avax"""
import json, sys, re, datetime
from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware
from eth_abi import encode

net = sys.argv[1]
if net == "eth":
    w3 = Web3(Web3.HTTPProvider("http://127.0.0.1:8599"))
    K = [w3.eth.account.create() for _ in range(4)]
    for a in K: w3.provider.make_request("anvil_setBalance", [a.address, hex(10**27)])
else:
    url = re.search(r"http://127\.0\.0\.1:965[02]/ext/bc/\w+/rpc", open("../avalanche/deploy.log").read()).group(0)
    w3 = Web3(Web3.HTTPProvider(url)); w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    keys = json.load(open("../avalanche/keys.json")); K = [w3.eth.account.from_key(keys[n]) for n in ("issuer", "alice", "bob", "mallory")]
issuer, alice, bob, mallory = K
log = []

def raw(who, tx):
    tx.update({"from": who.address, "nonce": w3.eth.get_transaction_count(who.address), "chainId": w3.eth.chain_id,
               "gas": 6_000_000 if not tx.get("to") else 1_000_000, "gasPrice": 5 * 10**9 if net == "eth" else 75 * 10**9})
    h = w3.eth.send_raw_transaction(who.sign_transaction(tx).raw_transaction)
    return w3.eth.wait_for_transaction_receipt(h, timeout=60)
def send(fn, who=issuer):
    r = raw(who, {"to": fn.address, "data": fn._encode_transaction_data()}); return r
def ok(fn, who=issuer): assert send(fn, who).status == 1, fn.fn_name
def deploy(abi, code, *args):
    r = raw(issuer, {"data": w3.eth.contract(abi=abi, bytecode=code).constructor(*args).data_in_transaction}); assert r.status == 1
    return w3.eth.contract(address=r.contractAddress, abi=abi)

if net == "avax":   # network allow list: enable the traders
    for who in (alice, bob, mallory):
        d = w3.keccak(text="setEnabled(address)")[:4] + encode(["address"], [who.address])
        assert raw(issuer, {"to": "0x0200000000000000000000000000000000000002", "data": d}).status == 1
B = "../ethereum/node_modules/@tokenysolutions/t-rex/artifacts/contracts/"
def trex(p): j = json.load(open(B + p + ".json")); return deploy(j["abi"], j["bytecode"])
ctr = trex("registry/implementation/ClaimTopicsRegistry.sol/ClaimTopicsRegistry")
tir = trex("registry/implementation/TrustedIssuersRegistry.sol/TrustedIssuersRegistry")
irs = trex("registry/implementation/IdentityRegistryStorage.sol/IdentityRegistryStorage")
ir = trex("registry/implementation/IdentityRegistry.sol/IdentityRegistry")
comp = trex("compliance/modular/ModularCompliance.sol/ModularCompliance")
bond = trex("token/Token.sol/Token")
for c in (ctr, tir, irs, comp): ok(c.functions.init())
ok(ir.functions.init(tir.address, ctr.address, irs.address)); ok(irs.functions.bindIdentityRegistry(ir.address))
ok(bond.functions.init(ir.address, comp.address, "Bond", "BOND", 0, "0x" + "0" * 40))
ok(ir.functions.addAgent(issuer.address)); ok(ir.functions.addAgent(bond.address)); ok(bond.functions.addAgent(issuer.address))
ok(bond.functions.unpause())
for i, who in enumerate((alice, bob), 1):   # mallory is not registered
    ok(ir.functions.registerIdentity(who.address, Web3.to_checksum_address(f"0x{i:040x}"), 360))
ok(bond.functions.mint(alice.address, 100))
J = json.load(open("build.json"))["contracts"]
c = J["Cash.sol:Plain"]; cash = deploy(c["abi"], c["bin"], bob.address, 1000)
ok(cash.functions.transfer(mallory.address, 300), bob)
d = J["Dvp.sol:Dvp"]; dvp = deploy(d["abi"], d["bin"])

def state(buyer):
    return (bond.functions.balanceOf(alice.address).call(), bond.functions.balanceOf(buyer.address).call(),
            cash.functions.balanceOf(alice.address).call(), cash.functions.balanceOf(buyer.address).call())
count = 0
def trade(label, buyer, qty, price, expect):
    global count
    ok(dvp.functions.offer(buyer.address, bond.address, cash.address, qty, price), alice)
    ok(bond.functions.approve(dvp.address, qty), alice); ok(cash.functions.approve(dvp.address, price), buyer)
    before = state(buyer); r = send(dvp.functions.accept(count), buyer); count += 1
    after = state(buyer); good = r.status == 1
    unchanged = before == after
    passed = good == expect and (good or unchanged)
    log.append({"step": label, "settled": good, "before": before, "after": after})
    print(f"{'OK  ' if passed else 'DIFF'} {label}: {'settled' if good else 'rejected'} | (seller bond, buyer bond, seller cash, buyer cash) {before} -> {after}")

trade("DvP success", bob, 10, 200, True)
trade("buyer lacks cash", bob, 10, 5000, False)
ok(bond.functions.setAddressFrozen(alice.address, True))
trade("seller frozen", bob, 10, 100, False)
ok(bond.functions.setAddressFrozen(alice.address, False))
trade("buyer not approved", mallory, 10, 100, False)
json.dump({"network": net, "time_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "steps": log},
          open(f"dvp_{net}_results.json", "w"), indent=1)
