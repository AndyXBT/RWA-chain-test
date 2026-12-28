"""Snapshot of fee and finality on public mainnets, plus BlackRock BUIDL basics. Read-only, no keys, stdlib only."""
import json, time, datetime, urllib.request

def http(url, body=None):
    req = urllib.request.Request(url, None if body is None else json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "User-Agent": "rwa-snapshot"})
    with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)

def rpc(url, method, params=()):
    r = http(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": list(params)})
    if "error" in r: raise RuntimeError(r["error"])
    return r["result"]

GAS = 91210   # permissioned ERC-3643 transfer measured in ethereum/ (reference for every EVM row)
EVM = {"Ethereum": ("https://ethereum-rpc.publicnode.com", "ethereum", "0x7712c34205737192402172409a8F7ccef8aA2AEc"),
       "Polygon": ("https://polygon-bor-rpc.publicnode.com", "polygon-ecosystem-token", None),
       "BNB Chain": ("https://bsc-rpc.publicnode.com", "binancecoin", None),
       "Arbitrum": ("https://arbitrum-one-rpc.publicnode.com", "ethereum", "0xA6525Ae43eDCd03dC08E775774dCAbd3bb925872"),
       "Avalanche C": ("https://avalanche-c-chain-rpc.publicnode.com", "avalanche-2", "0x53FC82f14F009009b440a706e31c9021E1196A2F"),
       "Rayls Public": ("https://mainnet-rpc.rayls.com", None, None)}   # gas paid in USDr, counted as $1
out = {"time_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "reference_gas": GAS, "chains": {}}
try:
    price = http("https://api.coingecko.com/api/v3/simple/price?vs_currencies=usd&ids=ethereum,polygon-ecosystem-token,binancecoin,avalanche-2,stellar,ripple,solana")
except Exception as e:
    price = {}; print("price lookup failed:", e)
usd = lambda i: price.get(i, {}).get("usd")
out["prices_usd"] = price

def save(name, row):
    out["chains"][name] = row; print(name, json.dumps(row))

for name, (url, coin, token) in EVM.items():
    try:
        head = rpc(url, "eth_getBlockByNumber", ["latest", False]); n = int(head["number"], 16); ts = int(head["timestamp"], 16)
        old = rpc(url, "eth_getBlockByNumber", [hex(n - 100), False])
        fin = rpc(url, "eth_getBlockByNumber", ["finalized", False])
        gp = int(rpc(url, "eth_gasPrice"), 16); p = 1.0 if coin is None else usd(coin)
        row = {"block": n, "chain_id": int(rpc(url, "eth_chainId"), 16), "avg_block_s": (ts - int(old["timestamp"], 16)) / 100,
               "finalized_lag_s": ts - int(fin["timestamp"], 16), "gas_price_gwei": gp / 1e9,
               "est_transfer_usd": None if p is None else round(GAS * gp / 1e18 * p, 6)}
        if token:
            call = lambda data: rpc(url, "eth_call", [{"to": token, "data": data}, hex(n)])
            row["buidl"] = {"supply": int(call("0x18160ddd"), 16) / 10 ** int(call("0x313ce567"), 16)}
            impl = rpc(url, "eth_getStorageAt", [token, "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc", hex(n)])
            row["buidl"]["upgradeable_eip1967_implementation"] = "0x" + impl[-40:]
        save(name, row)
    except Exception as e:
        save(name, {"error": str(e)[:200]})

try:
    h = "https://horizon.stellar.org"
    l = http(h + "/ledgers?order=desc&limit=101")["_embedded"]["records"]
    t = lambda x: datetime.datetime.fromisoformat(x["closed_at"].replace("Z", "+00:00")).timestamp()
    fee = int(http(h + "/fee_stats")["fee_charged"]["p50"]); p = usd("stellar")
    save("Stellar", {"ledger": l[0]["sequence"], "avg_ledger_s": (t(l[0]) - t(l[-1])) / 100, "median_fee_stroops": fee,
                     "est_transfer_usd": None if p is None else fee / 1e7 * p})
except Exception as e:
    save("Stellar", {"error": str(e)[:200]})
try:
    u = "https://xrplcluster.com/"
    q = lambda **k: http(u, {"method": "ledger", "params": [k]})["result"]["ledger"]
    a = q(ledger_index="validated"); n = int(a["ledger_index"]); b = q(ledger_index=n - 100)
    fee = int(http(u, {"method": "fee", "params": [{}]})["result"]["drops"]["median_fee"]); p = usd("ripple")
    save("XRPL", {"ledger": n, "avg_ledger_s": (a["close_time"] - b["close_time"]) / 100, "median_fee_drops": fee,
                  "est_transfer_usd": None if p is None else fee / 1e6 * p})
except Exception as e:
    save("XRPL", {"error": str(e)[:200]})
try:
    u = "https://api.mainnet-beta.solana.com"
    s = rpc(u, "getRecentPerformanceSamples", [10]); slot = sum(x["samplePeriodSecs"] for x in s) / sum(x["numSlots"] for x in s)
    both = http(u, [{"jsonrpc": "2.0", "id": i, "method": "getSlot", "params": [{"commitment": c}]} for i, c in enumerate(["processed", "finalized"])])
    by = {x["id"]: x["result"] for x in both}; lag = by[0] - by[1]; p = usd("solana")
    save("Solana", {"avg_slot_s": slot, "finalized_lag_s": lag * slot if lag > 0 else None, "base_fee_lamports": 5000,
                    "est_transfer_usd": None if p is None else 5000 / 1e9 * p})
except Exception as e:
    save("Solana", {"error": str(e)[:200]})
json.dump(out, open("live_results.json", "w"), indent=1); print("Saved: live_results.json")
