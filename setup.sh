#!/bin/bash
# Downloads pinned tools, changes ONE constant in the plugin (fd limit 32768 -> 20000), creates keys and genesis,
# then runs the control test. Needs curl, python3, objdump, web3, and ../ethereum npm package installed.
set -e; cd "$(dirname "$0")"; GH=https://github.com/ava-labs
curl -sSLf $GH/avalanchego/releases/download/v1.14.0/avalanchego-linux-amd64-v1.14.0.tar.gz | tar xz
curl -sSLf $GH/avalanche-cli/releases/download/v1.9.7/avalanche-cli_1.9.7_linux_amd64.tar.gz | tar xz avalanche
curl -sSLf $GH/subnet-evm/releases/download/v0.8.0/subnet-evm_0.8.0_linux_amd64.tar.gz | tar xz subnet-evm
python3 - <<'PY'
import re, subprocess
d = subprocess.run(["objdump","-d","--no-show-raw-insn","subnet-evm"],capture_output=True,text=True,check=True).stdout.splitlines()
h=[int(x.split(":")[0],16) for i,l in enumerate(d) if "call" in l and "utils/ulimit.Set>" in l for x in d[i-8:i] if re.search(r"mov\s+\$0x8000,%eax",x)]
assert len(h)==1
b=bytearray(open("subnet-evm","rb").read()); o=h[0]-0x400000; assert b[o:o+5]==bytes.fromhex("b800800000")
b[o:o+5]=b"\xb8"+(20000).to_bytes(4,"little"); open("subnet-evm","wb").write(b)
PY
python3 - <<'PY'
import json
from eth_account import Account
acc={n:Account.create() for n in ["issuer","alice","bob","mallory"]}
json.dump({n:a.key.hex() for n,a in acc.items()},open("keys.json","w"))
cfg={"chainId":77777,"subnetEVMTimestamp":0,"txAllowListConfig":{"blockTimestamp":0,"adminAddresses":[acc["issuer"].address]},
 "feeConfig":{"gasLimit":15000000,"targetBlockRate":2,"minBaseFee":25000000000,"targetGas":15000000,"baseFeeChangeDenominator":36,"minBlockGasCost":0,"maxBlockGasCost":1000000,"blockGasCostStep":200000}}
for f in ["homestead","eip150","eip155","eip158","byzantium","constantinople","petersburg","istanbul","muirGlacier"]: cfg[f+"Block"]=0
z="0x"+"00"*32
json.dump({"config":cfg,"alloc":{a.address[2:]:{"balance":"0x52B7D2DCC80CD2E4000000"} for a in acc.values()},"nonce":"0x0","timestamp":"0x0","extraData":"0x00","gasLimit":"0xE4E1C0","difficulty":"0x0","mixHash":z,"coinbase":"0x"+"00"*20,"number":"0x0","gasUsed":"0x0","parentHash":z},open("genesis.json","w"))
PY
chmod +x avago.sh; mkdir -p ~/.avalanche-cli; [ -f ~/.avalanche-cli/config.json ] || echo '{}' > ~/.avalanche-cli/config.json
./avalanche blockchain create rwa --custom --custom-vm-path $PWD/subnet-evm --genesis genesis.json --sovereign=false --icm=false --evm-token TST --force --skip-update-check >create.log 2>&1
solc --evm-version paris --optimize --combined-json abi,bin Plain.sol > plain.json
./avalanche network clean --skip-update-check >/dev/null 2>&1 || true   # deletes any local avalanche-cli network
./avalanche blockchain deploy rwa --local --ewoq --avalanchego-path $PWD/avago.sh --num-nodes 2 --skip-update-check >deploy.log 2>&1
python3 avax_test.py
