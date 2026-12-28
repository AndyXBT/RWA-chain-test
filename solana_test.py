"""RWA issuer controls with Solana's Token-2022 program in LiteSVM (in-process VM, not a network).
Controls: DefaultAccountState=Frozen (holders must be approved), freeze authority, PermanentDelegate."""
import json, datetime
from solders.litesvm import LiteSVM
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.instruction import Instruction, AccountMeta
from solders.system_program import create_account, CreateAccountParams
from solders.message import Message
from solders.transaction import Transaction

T22 = Pubkey.from_string("TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
svm = LiteSVM()
issuer, alice, bob, mallory, mint = (Keypair() for _ in range(5))
for k in (issuer, alice, bob, mallory): svm.airdrop(k.pubkey(), 10**10)
log = []

def ix(data, *accounts):   # accounts: (pubkey, is_signer, is_writable)
    return Instruction(T22, bytes(data), [AccountMeta(*a) for a in accounts])

def send(ixs, signers):
    msg = Message.new_with_blockhash(ixs, signers[0].pubkey(), svm.latest_blockhash())
    r = svm.send_transaction(Transaction(signers, msg, svm.latest_blockhash()))
    svm.expire_blockhash()
    return r

def step(label, ixs, signers, expect_ok):
    r = send(ixs, signers)
    ok = type(r).__name__ == "TransactionMetadata"
    meta = r if ok else r.meta()
    reason = "" if ok else next((l.split("Program log: ")[-1] for l in meta.logs() if "Error" in l), str(r.err()))
    log.append({"step": label, "expected": "success" if expect_ok else "rejected",
                "got": "success" if ok else "rejected", "reason": reason, "compute_units": meta.compute_units_consumed()})
    print(f"{'OK  ' if ok == expect_ok else 'DIFF'} {label}: {'success' if ok else 'rejected - ' + reason}")

def new_account(key, space, init):
    make = create_account(CreateAccountParams(from_pubkey=issuer.pubkey(), to_pubkey=key.pubkey(),
        lamports=svm.minimum_balance_for_rent_exemption(space), space=space, owner=T22))
    return [make] + init

M, I = mint.pubkey(), issuer.pubkey()
step("create mint with controls", new_account(mint, 207, [
    ix([35] + list(bytes(I)), (M, False, True)),                                   # permanent delegate
    ix([28, 0, 2], (M, False, True)),                                              # new accounts start frozen
    ix([20, 0] + list(bytes(I)) + [1] + list(bytes(I)), (M, False, True))]),       # initialize mint
    [issuer, mint], True)

acct = {}
for name, owner in [("alice", alice), ("bob", bob), ("mallory", mallory)]:
    k = Keypair(); acct[name] = k.pubkey()
    step(f"open token account for {name}", new_account(k, 170, [
        ix([18] + list(bytes(owner.pubkey())), (k.pubkey(), False, True), (M, False, False))]), [issuer, k], True)

thaw = lambda a, who=None: ix([11], (a, False, True), (M, False, False), ((who or issuer).pubkey(), True, False))
freeze = lambda a, who=None: ix([10], (a, False, True), (M, False, False), ((who or issuer).pubkey(), True, False))
def move(src, dst, n, auth):
    return ix([12] + list(n.to_bytes(8, "little")) + [0], (src, False, True), (M, False, False), (dst, False, True), (auth.pubkey(), True, False))
A, B, X = acct["alice"], acct["bob"], acct["mallory"]
treasury = Keypair(); TR = treasury.pubkey()
step("open treasury account", new_account(treasury, 170, [ix([18] + list(bytes(I)), (TR, False, True), (M, False, False))]), [issuer, treasury], True)
for name, a in [("alice", A), ("bob", B), ("treasury", TR)]:
    step(f"issuer approves (thaws) {name}", [thaw(a)], [issuer], True)

step("issue 100 to alice", [ix([7] + list((100).to_bytes(8, "little")), (M, False, True), (A, False, True), (I, True, False))], [issuer], True)
step("alice -> mallory (not approved)", [move(A, X, 10, alice)], [alice], False)
step("alice -> bob (approved)", [move(A, B, 10, alice)], [alice], True)
step("bob (not freeze authority) tries to freeze alice", [freeze(A, bob)], [bob], False)
step("issuer freezes alice", [freeze(A)], [issuer], True)
step("frozen alice -> bob", [move(A, B, 10, alice)], [alice], False)
step("forced transfer 50 while still frozen", [move(A, TR, 50, issuer)], [issuer], False)
step("thaw + forced transfer 50 + refreeze in one transaction", [thaw(A), move(A, TR, 50, issuer), freeze(A)], [issuer], True)

bal = {n: int.from_bytes(bytes(svm.get_account(a).data)[64:72], "little") for n, a in acct.items()}
print("Balances read from account data, no key needed:", bal)
json.dump({"network": "LiteSVM (Solana VM in process, not a network)", "program": "Token-2022",
           "time_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "steps": log, "balances": bal},
          open("solana_results.json", "w"), indent=1)
