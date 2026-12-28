"""DvP on XRPL Testnet: MPT bond for MPT cash in one Batch transaction (BatchV1_1, AllOrNothing)."""
import json, datetime
from xrpl.clients import JsonRpcClient
from xrpl.wallet import generate_faucet_wallet
from xrpl.transaction import autofill, sign, submit_and_wait, sign_multiaccount_batch
from xrpl.models.transactions import (Batch, BatchFlag, MPTokenIssuanceCreate, MPTokenIssuanceCreateFlag,
    MPTokenAuthorize, MPTokenIssuanceSet, MPTokenIssuanceSetFlag, Payment)
from xrpl.models.amounts import MPTAmount
from xrpl.models.requests import Tx, AccountObjects

client = JsonRpcClient("https://s.altnet.rippletest.net:51234")
log = []

def must(tx, wallet):
    r = submit_and_wait(sign(autofill(tx, client), wallet), client).result
    assert r["meta"]["TransactionResult"] == "tesSUCCESS", r["meta"]["TransactionResult"]
    return r

print("Setting up accounts and two tokens...")
issuer, alice, bob, mallory = (generate_faucet_wallet(client) for _ in range(4))
F = MPTokenIssuanceCreateFlag
def new_token():
    r = must(MPTokenIssuanceCreate(account=issuer.address, maximum_amount="1000000",
             flags=F.TF_MPT_REQUIRE_AUTH | F.TF_MPT_CAN_LOCK | F.TF_MPT_CAN_TRANSFER), issuer)
    return client.request(Tx(transaction=r["hash"])).result["meta"]["mpt_issuance_id"]
BOND, CASH = new_token(), new_token()
amt = lambda i, v: MPTAmount(mpt_issuance_id=i, value=str(v))
for w in (alice, bob, mallory):
    for m in (BOND, CASH):
        must(MPTokenAuthorize(account=w.address, mptoken_issuance_id=m), w)
for w, m in [(alice, BOND), (alice, CASH), (bob, BOND), (bob, CASH), (mallory, CASH)]:   # mallory NOT approved for BOND
    must(MPTokenAuthorize(account=issuer.address, mptoken_issuance_id=m, holder=w.address), issuer)
for w, m, v in [(alice, BOND, 100), (bob, CASH, 1000), (mallory, CASH, 300)]:
    must(Payment(account=issuer.address, destination=w.address, amount=amt(m, v)), issuer)

def bal(w, m):
    objs = client.request(AccountObjects(account=w.address)).result["account_objects"]
    return next((int(o.get("MPTAmount", 0)) for o in objs if o.get("MPTokenIssuanceID") == m), 0)

def trade(label, buyer, qty, price, expect):
    state = lambda: (bal(alice, BOND), bal(buyer, BOND), bal(alice, CASH), bal(buyer, CASH))
    before = state()
    batch = Batch(account=alice.address, flags=BatchFlag.TF_ALL_OR_NOTHING, fee="200", raw_transactions=[
        Payment(account=buyer.address, destination=alice.address, amount=amt(CASH, price)),
        Payment(account=alice.address, destination=buyer.address, amount=amt(BOND, qty))])
    try:
        filled = autofill(batch, client)
        signed = sign(sign_multiaccount_batch(buyer, filled), alice)   # buyer signs the batch, seller submits
        code, h = submit_and_wait(signed, client).result["meta"]["TransactionResult"], signed.get_hash()
    except Exception as e:
        code, h = str(e)[:160], None
    after = state(); settled = before != after
    both = after == (before[0] - qty, before[1] + qty, before[2] + price, before[3] - price)
    passed = (settled and both) if expect else not settled
    log.append({"step": label, "outer_result": code, "hash": h, "settled": settled, "before": before, "after": after})
    print(f"{'OK  ' if passed else 'DIFF'} {label}: outer {code} | {'settled' if settled else 'nothing moved'} {before} -> {after}")

trade("DvP success", bob, 10, 200, True)
trade("buyer lacks cash", bob, 10, 5000, False)
lock = lambda f: must(MPTokenIssuanceSet(account=issuer.address, mptoken_issuance_id=BOND, holder=alice.address, flags=f), issuer)
lock(MPTokenIssuanceSetFlag.TF_MPT_LOCK); trade("seller locked", bob, 10, 100, False); lock(MPTokenIssuanceSetFlag.TF_MPT_UNLOCK)
trade("buyer not approved", mallory, 10, 100, False)
json.dump({"network": "XRPL Testnet", "time_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
           "bond": BOND, "cash": CASH, "steps": log}, open("xrpl_dvp_results.json", "w"), indent=1)
print("Saved: xrpl_dvp_results.json")
