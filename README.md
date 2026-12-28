# RWA chain tests: who may hold, who can freeze, who can see

Tests run 27 December 2026. Author disclosure: Rayls ambassador. The same questions were put to every network.
Controls run on **different environments**, so read the second column before comparing.

| Folder | Where it ran | Controls | DvP |
|---|---|---|---|
| `ethereum/` | local anvil, official ERC-3643 (T-REX 4.1.6) | 7/7 as expected | 4/4 |
| `solana/` | LiteSVM; confidential test on a local validator | 16/16, confidential 19/19 | 4/4 |
| `stellar/` | **public testnet** | 12/12 | 4/4 |
| `xrpl/` | **public testnet** | 12/12 | 4/4 (Batch) |
| `avalanche/` | local 2-node L1 (one plugin constant patched) | 13/13 | 4/4 |
| `canton/` | local, 5 participant nodes, own Daml contracts | 5 control + 4 DvP steps as expected | included |
| `rayls/` | Foundry, Rayls' own contracts and functions | 11/11 | 4/4 |

"As expected" means the behaviour matched what the test predicted, including unfavourable behaviour.

## Reproduce
Commands were run in a Linux container. The assembled repository has **not** been replayed on a clean machine.

- **ethereum**: `npm i @tokenysolutions/t-rex@4.1.6`; start `anvil --port 8599`; `python3 eth_test.py`.
  DvP: `solc --evm-version paris --optimize --combined-json abi,bin Dvp.sol Cash.sol > build.json`, then `python3 dvp_evm.py eth`.
- **avalanche**: `bash setup.sh` (install the ethereum npm package first; `solc` 0.8.24 on PATH).
  DvP: with the network running, `python3 dvp_evm.py avax` from `ethereum/`.
- **solana**: `pip install solders`; `python3 solana_test.py`; `python3 dvp_solana.py`.
  `solana_confidential.sh` needs Agave 4.5.2 tools, `spl_token_2022` 11.1.0 as `t22.so`, and `spl-record` 0.4.0 built from
  source with Solana platform-tools as `record.so`.
- **stellar**, **xrpl**: `pip install stellar-sdk xrpl-py`, then run each script. Copy the `*_results.json` files next to them.
- **canton**: Canton 3.4.11 and `damlc` from Daml SDK 3.4.11, Java 21; `damlc build`, then `bash go.sh` (edit the paths).
- **rayls**: check out `rayls-sovereign-contracts` at `ed886388`, `npm ci`, add `forge-std`, copy the `.sol` files to
  `src/test/rwa/`, run `forge test --match-path "src/test/rwa/*"`.
  Privacy: check out `rayls-sovereign-relayer` at the commit in `privacy/COMMIT`; `python3 build.py <path>`;
  `cd mod && GOFLAGS=-mod=mod GOPROXY=direct go test -v ./test/` (Go 1.26).
- **live-data**: `python3 live_data.py` (public mainnet RPCs, read-only).

## Main limits
- Rayls: endpoints, registries, user list and relayer are stubbed; no Sovereign network or Hub was run.
  The privacy test runs functions copied from the relayer, not the relayer itself, and no zero-knowledge proof.
- Canton and the DvP contracts encode my own design.
- No security audit. Local runs say nothing about cost or speed.
