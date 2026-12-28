"""RWA issuer controls on Stellar Testnet with a classic asset. Test accounts and friendbot funds only."""
import json, time, datetime, requests
from stellar_sdk import (Server, Keypair, Asset, Network, TransactionBuilder, AuthorizationFlag,
                         TrustLineFlags)

URL = "https://horizon-testnet.stellar.org"
server = Server(URL)
log = []

def run(label, signer, add, expected):
    tb = TransactionBuilder(server.load_account(signer.public_key), Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)
    add(tb)
    tx = tb.set_timeout(60).build(); tx.sign(signer)
    start = time.time()
    try:
        r = server.submit_transaction(tx); code, fee = "success", r.get("fee_charged")
    except Exception as e:
        codes = (getattr(e, "extras", None) or {}).get("result_codes", {})
        code, fee = ",".join(codes.get("operations", [])) or codes.get("transaction") or str(e)[:160], None
    row = {"step": label, "expected": expected, "got": code, "seconds": round(time.time() - start, 1),
           "fee_stroops": fee, "hash": tx.hash_hex()}
    log.append(row)
    print(f"{'OK  ' if code == expected else 'DIFF'} {label}: {code} ({row['seconds']}s, fee {fee})")
    return code

print("Creating 4 test accounts with friendbot...")
issuer, alice, bob, mallory = (Keypair.random() for _ in range(4))
for kp in (issuer, alice, bob, mallory):
    requests.get("https://friendbot.stellar.org", params={"addr": kp.public_key}, timeout=90).raise_for_status()
asset = Asset("RWA", issuer.public_key)
flags = AuthorizationFlag.AUTHORIZATION_REQUIRED | AuthorizationFlag.AUTHORIZATION_REVOCABLE | AuthorizationFlag.AUTHORIZATION_CLAWBACK_ENABLED
run("issuer turns on controls", issuer, lambda t: t.append_set_options_op(set_flags=flags), "success")
for name, kp in [("alice", alice), ("bob", bob), ("mallory", mallory)]:
    run(f"{name} opens trustline", kp, lambda t: t.append_change_trust_op(asset), "success")

def authorize(label, kp, on):
    kw = {"set_flags": TrustLineFlags.AUTHORIZED_FLAG} if on else {"clear_flags": TrustLineFlags.AUTHORIZED_FLAG}
    run(label, issuer, lambda t: t.append_set_trust_line_flags_op(kp.public_key, asset, **kw), "success")

def pay(label, src, dst, amount, expected):
    run(label, src, lambda t: t.append_payment_op(dst.public_key, asset, amount), expected)

authorize("issuer approves alice", alice, True)
authorize("issuer approves bob", bob, True)
pay("issue 100 to alice", issuer, alice, "100", "success")
pay("alice -> mallory (not approved)", alice, mallory, "10", "op_not_authorized")
pay("alice -> bob (approved)", alice, bob, "10", "success")
authorize("issuer freezes alice", alice, False)
pay("frozen alice -> bob", alice, bob, "10", "op_src_not_authorized")
run("issuer claws back 50 from alice", issuer, lambda t: t.append_clawback_op(asset, alice.public_key, "50"), "success")

print("\nBalances read with no key or login:")
balances = {}
for name, kp in [("alice", alice), ("bob", bob), ("mallory", mallory)]:
    acc = requests.get(f"{URL}/accounts/{kp.public_key}", timeout=60).json()
    balances[name] = [b["balance"] for b in acc["balances"] if b.get("asset_code") == "RWA"]
    print(" ", name, kp.public_key, balances[name])

json.dump({"network": "Stellar Testnet", "time_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
           "asset": f"RWA:{issuer.public_key}", "steps": log, "public_balances": balances},
          open("stellar_results.json", "w"), indent=1)
print("\nSaved: stellar_results.json")
