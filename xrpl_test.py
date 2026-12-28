"""RWA issuer controls on XRPL Testnet with a Multi-Purpose Token. Test accounts and faucet funds only."""
import json, time, datetime
from xrpl.clients import JsonRpcClient
from xrpl.wallet import generate_faucet_wallet
from xrpl.transaction import autofill_and_sign, submit_and_wait
from xrpl.models.transactions import (MPTokenIssuanceCreate, MPTokenIssuanceCreateFlag, MPTokenAuthorize,
    MPTokenIssuanceSet, MPTokenIssuanceSetFlag, Payment, Clawback)
from xrpl.models.amounts import MPTAmount
from xrpl.models.requests import Tx, AccountObjects

client = JsonRpcClient("https://s.altnet.rippletest.net:51234")
log = []

def run(label, tx, wallet, expected):
    signed = autofill_and_sign(tx, client, wallet)
    start = time.time()
    try:
        code = submit_and_wait(signed, client).result["meta"]["TransactionResult"]
    except Exception as e:
        code = str(e).replace("Transaction failed: ", "")[:160]
    row = {"step": label, "expected": expected, "got": code, "seconds": round(time.time() - start, 1),
           "fee_drops": signed.fee, "hash": signed.get_hash()}
    log.append(row)
    print(f"{'OK  ' if code.startswith(expected) else 'DIFF'} {label}: {code} ({row['seconds']}s, fee {signed.fee} drops)")
    return code

print("Requesting 4 test accounts from the faucet...")
issuer, alice, bob, mallory = (generate_faucet_wallet(client) for _ in range(4))
F = MPTokenIssuanceCreateFlag
create = MPTokenIssuanceCreate(account=issuer.address, maximum_amount="1000000",
    flags=F.TF_MPT_REQUIRE_AUTH | F.TF_MPT_CAN_LOCK | F.TF_MPT_CAN_CLAWBACK | F.TF_MPT_CAN_TRANSFER)
if run("create token", create, issuer, "tesSUCCESS") != "tesSUCCESS":
    raise SystemExit("Token not created; send the output above.")
mpt = client.request(Tx(transaction=log[-1]["hash"])).result["meta"]["mpt_issuance_id"]
amt = lambda v: MPTAmount(mpt_issuance_id=mpt, value=str(v))

for name, w in [("alice", alice), ("bob", bob), ("mallory", mallory)]:
    run(f"{name} opts in", MPTokenAuthorize(account=w.address, mptoken_issuance_id=mpt), w, "tesSUCCESS")
for name, w in [("alice", alice), ("bob", bob)]:
    run(f"issuer approves {name}", MPTokenAuthorize(account=issuer.address, mptoken_issuance_id=mpt, holder=w.address), issuer, "tesSUCCESS")

def pay(label, src, dst, value, expected):
    run(label, Payment(account=src.address, destination=dst.address, amount=amt(value)), src, expected)

pay("issue 100 to alice", issuer, alice, 100, "tesSUCCESS")
pay("alice -> mallory (not approved)", alice, mallory, 10, "tecNO_AUTH")
pay("alice -> bob (approved)", alice, bob, 10, "tesSUCCESS")
run("issuer locks alice", MPTokenIssuanceSet(account=issuer.address, mptoken_issuance_id=mpt, holder=alice.address,
    flags=MPTokenIssuanceSetFlag.TF_MPT_LOCK), issuer, "tesSUCCESS")
pay("locked alice -> bob", alice, bob, 10, "tecLOCKED")
run("issuer claws back 50 from alice", Clawback(account=issuer.address, holder=alice.address, amount=amt(50)), issuer, "tesSUCCESS")

print("\nBalances read with no key or login:")
balances = {}
for name, w in [("alice", alice), ("bob", bob), ("mallory", mallory)]:
    objs = client.request(AccountObjects(account=w.address)).result["account_objects"]
    balances[name] = [o.get("MPTAmount", "0") for o in objs if o.get("LedgerEntryType") == "MPToken"]
    print(" ", name, w.address, balances[name])

json.dump({"network": "XRPL Testnet", "time_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
           "mpt_issuance_id": mpt, "steps": log, "public_balances": balances}, open("xrpl_results.json", "w"), indent=1)
print("\nSaved: xrpl_results.json")
