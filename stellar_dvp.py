"""DvP (bond for cash, one transaction) on Stellar Testnet with a classic asset. Test accounts and friendbot funds only."""
import json, time, datetime, requests
from stellar_sdk import (Server, Keypair, Asset, Network, TransactionBuilder, AuthorizationFlag,
                         TrustLineFlags)

URL = "https://horizon-testnet.stellar.org"
server = Server(URL)
log = []

def submit(source, signers, add):
    tb = TransactionBuilder(server.load_account(source.public_key), Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)
    add(tb); tx = tb.set_timeout(60).build()
    for s in signers: tx.sign(s)
    try:
        server.submit_transaction(tx); return "success", tx.hash_hex()
    except Exception as e:
        codes = (getattr(e, "extras", None) or {}).get("result_codes", {})
        return ",".join(codes.get("operations", [])) or codes.get("transaction") or str(e)[:160], tx.hash_hex()

def must(source, add): 
    code, _ = submit(source, [source], add); assert code == "success", code

print("Creating accounts with friendbot...")
issuer, alice, bob, mallory = (Keypair.random() for _ in range(4))
for kp in (issuer, alice, bob, mallory):
    requests.get("https://friendbot.stellar.org", params={"addr": kp.public_key}, timeout=90).raise_for_status()
BOND, CASH = Asset("BOND", issuer.public_key), Asset("CASH", issuer.public_key)
F = AuthorizationFlag
must(issuer, lambda t: t.append_set_options_op(set_flags=F.AUTHORIZATION_REQUIRED | F.AUTHORIZATION_REVOCABLE))
for kp in (alice, bob, mallory):
    must(kp, lambda t: t.append_change_trust_op(BOND).append_change_trust_op(CASH))
def auth(kp, asset, on=True):
    kw = {"set_flags" if on else "clear_flags": TrustLineFlags.AUTHORIZED_FLAG}
    must(issuer, lambda t: t.append_set_trust_line_flags_op(kp.public_key, asset, **kw))
for kp, asset in [(alice, BOND), (alice, CASH), (bob, BOND), (bob, CASH), (mallory, CASH)]:
    auth(kp, asset)   # mallory is NOT approved for BOND
must(issuer, lambda t: t.append_payment_op(alice.public_key, BOND, "100").append_payment_op(bob.public_key, CASH, "1000").append_payment_op(mallory.public_key, CASH, "300"))

def bal(kp, code):
    acc = requests.get(f"{URL}/accounts/{kp.public_key}", timeout=60).json()
    return next((float(b["balance"]) for b in acc["balances"] if b.get("asset_code") == code), 0.0)

def trade(label, buyer, qty, price, expect):
    state = lambda: (bal(alice, "BOND"), bal(buyer, "BOND"), bal(alice, "CASH"), bal(buyer, "CASH"))
    before = state()
    code, h = submit(alice, [alice, buyer], lambda t: t
        .append_payment_op(alice.public_key, CASH, price, source=buyer.public_key)
        .append_payment_op(buyer.public_key, BOND, qty, source=alice.public_key))
    after = state(); good = code == "success"
    passed = good == expect and (good or before == after)
    log.append({"step": label, "result": code, "hash": h, "before": before, "after": after})
    print(f"{'OK  ' if passed else 'DIFF'} {label}: {code} {before} -> {after}")

trade("DvP success", bob, "10", "200", True)
trade("buyer lacks cash", bob, "10", "5000", False)
auth(alice, BOND, False); trade("seller frozen", bob, "10", "100", False); auth(alice, BOND)
trade("buyer not approved", mallory, "10", "100", False)
json.dump({"network": "Stellar Testnet", "time_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "steps": log},
          open("stellar_dvp_results.json", "w"), indent=1)
print("Saved: stellar_dvp_results.json")
