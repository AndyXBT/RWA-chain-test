#!/bin/bash
# Token-2022 confidential transfer vs issuer controls, on a local solana-test-validator.
# Needs Agave 4.5.2 tools on PATH, t22.so (spl_token_2022 11.1.0) and record.so (spl-record 0.4.0) in this folder.
set -u; for c in solana solana-keygen solana-test-validator spl-token python3; do command -v $c >/dev/null || { echo "missing tool: $c"; exit 1; }; done
rm -rf ledger keys; mkdir keys
T22=TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb
solana-test-validator --ledger ledger --quiet --upgradeable-program $T22 t22.so none \
  --bpf-program recr1L3PCGKLbckBqMNcJhuuyU1zgo8nBhfLVsJNwr5 record.so > validator.log 2>&1 & V=$!
trap "kill $V" EXIT
U="--url http://127.0.0.1:8899"
for i in $(seq 1 60); do solana $U block-height >/dev/null 2>&1 && break; sleep 1; done
for n in issuer alice bob; do solana-keygen new --no-bip39-passphrase -s -o keys/$n.json >/dev/null; done
solana $U airdrop 100 $(solana-keygen pubkey keys/issuer.json) >/dev/null
T="spl-token $U --fee-payer keys/issuer.json"
M=$($T create-token --program-2022 --enable-confidential-transfers auto --enable-permanent-delegate --enable-freeze \
    --default-account-state frozen --mint-authority keys/issuer.json --output json | python3 -c 'import json,sys;print(json.load(sys.stdin)["commandOutput"]["address"])')
for n in alice bob; do $T create-account $M --owner $(solana-keygen pubkey keys/$n.json) >/dev/null 2>&1; done
ata(){ spl-token $U address --token $M --owner $(solana-keygen pubkey keys/$1.json) --program-2022 --verbose | awk '/Associated/{print $NF}'; }
A=$(ata alice); B=$(ata bob); AO="--owner keys/alice.json"; BO="--owner keys/bob.json"; FZ="--freeze-authority keys/issuer.json"
step(){ label=$1; want=$2; shift 2
  if out=$("$@" 2>&1) && ! grep -qiE "^error|rpc response error" <<<"$out"; then got=success; why=""; else got=rejected
    why=$(grep -oiE "Account is frozen|insufficient funds[^\"]*|owner does not match" <<<"$out" | head -1); fi
  [ $got = rejected ] && [ -z "$why" ] && got="failed for another reason"
  [ "$got" = $want ] && m=OK || m=DIFF; echo "$m  $label: $got ${why:+- $why}"; }
pub(){ echo "    public balances: alice=$(spl-token $U balance --address $A) bob=$(spl-token $U balance --address $B)"; }

step "configure alice confidential account" success $T configure-confidential-transfer-account --address $A $AO
step "configure bob confidential account" success $T configure-confidential-transfer-account --address $B $BO
step "issuer thaws alice" success $T thaw $A $FZ
step "issuer thaws bob" success $T thaw $B $FZ
step "mint 100 to alice" success $T mint $M 100 $A --mint-authority keys/issuer.json
step "alice moves 60 into confidential balance" success $T deposit-confidential-tokens $M 60 --address $A $AO
step "alice applies pending balance" success $T apply-pending-balance --address $A $AO
step "confidential transfer 10 alice -> bob" success $T transfer $M 10 $B --from $A $AO --confidential
step "bob applies pending balance" success $T apply-pending-balance --address $B $BO
pub
step "permanent delegate takes 95 (public is 40)" rejected $T transfer $M 95 $B --from $A --owner keys/issuer.json
step "permanent delegate takes the public 40" success $T transfer $M 40 $B --from $A --owner keys/issuer.json
step "issuer freezes alice" success $T freeze $A $FZ
step "frozen alice sends confidentially" rejected $T transfer $M 1 $B --from $A $AO --confidential
step "frozen alice withdraws from confidential" rejected $T withdraw-confidential-tokens $M 50 --address $A $AO
pub
step "issuer thaws alice again" success $T thaw $A $FZ
step "alice withdraws her hidden 50 (proves it was not taken)" success $T withdraw-confidential-tokens $M 50 --address $A $AO
step "bob withdraws the hidden 10 (proves it arrived)" success $T withdraw-confidential-tokens $M 10 --address $B $BO
pub
