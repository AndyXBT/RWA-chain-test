"""DvP with with Solana's Token-2022 program in LiteSVM (in-process VM, not a network).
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

I = issuer.pubkey()
thaw = lambda a, m: ix([11], (a, False, True), (m, False, False), (I, True, False))
freeze = lambda a, m: ix([10], (a, False, True), (m, False, False), (I, True, False))
def move(src, m, dst, n, auth):
    return ix([12] + list(n.to_bytes(8, "little")) + [0], (src, False, True), (m, False, False), (dst, False, True), (auth.pubkey(), True, False))
def make_mint():
    m = Keypair()
    r = send(new_account(m, 207, [ix([35] + list(bytes(I)), (m.pubkey(), False, True)), ix([28, 0, 2], (m.pubkey(), False, True)),
             ix([20, 0] + list(bytes(I)) + [1] + list(bytes(I)), (m.pubkey(), False, True))]), [issuer, m])
    assert type(r).__name__ == "TransactionMetadata"; return m.pubkey()
BOND, CASH = make_mint(), make_mint()
def account(owner, m, approve=True):
    k = Keypair()
    assert type(send(new_account(k, 170, [ix([18] + list(bytes(owner.pubkey())), (k.pubkey(), False, True), (m, False, False))]), [issuer, k])).__name__ == "TransactionMetadata"
    if approve: send([thaw(k.pubkey(), m)], [issuer])
    return k.pubkey()
sb, sc = account(alice, BOND), account(alice, CASH)
bb, bc = account(bob, BOND), account(bob, CASH)
mb, mc = account(mallory, BOND, approve=False), account(mallory, CASH)
def mint(m, a, n): send([ix([7] + list(n.to_bytes(8, "little")), (m, False, True), (a, False, True), (I, True, False))], [issuer])
mint(BOND, sb, 100); mint(CASH, bc, 1000); mint(CASH, mc, 300)
amount = lambda a: int.from_bytes(bytes(svm.get_account(a).data)[64:72], "little")
def trade(label, buyer, b_bond, b_cash, qty, price, expect):
    state = lambda: (amount(sb), amount(b_bond), amount(sc), amount(b_cash))
    before = state()
    r = send([move(b_cash, CASH, sc, price, buyer), move(sb, BOND, b_bond, qty, alice)], [buyer, alice])   # one transaction, two signers
    good = type(r).__name__ == "TransactionMetadata"; after = state()
    passed = good == expect and (good or before == after)
    log.append({"step": label, "settled": good, "before": before, "after": after})
    print(f"{'OK  ' if passed else 'DIFF'} {label}: {'settled' if good else 'rejected'} {before} -> {after}")
trade("DvP success", bob, bb, bc, 10, 200, True)
trade("buyer lacks cash", bob, bb, bc, 10, 5000, False)
send([freeze(sb, BOND)], [issuer])
trade("seller frozen", bob, bb, bc, 10, 100, False)
send([thaw(sb, BOND)], [issuer])
trade("buyer not approved", mallory, mb, mc, 10, 100, False)
json.dump({"network": "LiteSVM, Token-2022", "steps": log}, open("dvp_solana_results.json", "w"), indent=1)
