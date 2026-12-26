# O-H2 Gap-Audit: Triple Node Observations x Outage Resilience

**Cell:** Expanded 11x10 matrix `O-H2` (Triple Node observations x Outage resilience [hope])
**Current Honest Score:** `1/2` (partial / not-yet-2)
**Score Verdict:** The score stays at `1/2` until a real outage, offline-boot, archive-replay, and multi-host failover transcript with gap timings and complete-check ratios is captured and published.

## 1. Pinned Primary Sources Audited

- **Capability matrix gist (`6bc859e2`):**
  - Pinned revision: `43247b0cc166738481a02245e4c1250d9262ce0c` (`2026-12-26T00:23:28Z`, `https://gist.github.com/staccDOTsol/6bc859e24401e5973961f4e51ff5cbc6/43247b0cc166738481a02245e4c1250d9262ce0c`).
  - Current gist head (verified `2026-12-26T08:31Z` and re-verified `2026-12-26T15:25Z`): `abcbd5e7ef8af79bf8e33f7649af00231125306e` (`2026-12-26T01:31:22Z`).
  - `expanded-capabilities.md` is byte-identical at both `43247b0c` and `abcbd5e7`: `sha256=bfc6ce7573e8621950deb0e9ffadacadd31706c5542f2cb0a1877f90268c24c4` (19,487 bytes).
  - **Row O link inventory:** The `O` row (`### O: Triple Node independent observations`) links only the pinned EVM mainnet demo (`https://github.com/staccDOTsol/triple-node/blob/a8efa2429f97a4afbe44797623f50fbedb96a7b6/evm-mainnet-demo.json`). It links no Solana live-query transcript, no outage transcript, and no failover proof.
- **Hugging Face Space (`staccs/triple-node`):**
  - Pinned revision: `5a9774ee9491750ddeb8172be6785348ac824262` (`https://huggingface.co/spaces/staccs/triple-node/tree/5a9774ee9491750ddeb8172be6785348ac824262`).
  - `happ/receipts/mainnet-status.json`: `sha256=8029391ec580a01383019a79e0a3a5d9a8d393e404939219ff2fbab490fb8909` (2,725 bytes).
  - Declared scope inside `mainnet-status.json`: `"Synthetic public demo only"`.
  - Its `README.md` explicitly states: `"This Space replays the public test receipt, not a live network query."`
  - Zero files scanned in the Space (`README.md`, `happ/receipts/manifest.json`, `happ/receipts/results.json`) contain an outage, offline-boot, archive-replay, or multi-host failover transcript.
- **Anchored Solana mainnet transaction referenced in `mainnet-status.json`:**
  - Signature: `2tS3kRNdYGKRLUy2xwHseo4jp4yAKTUgPoDS1EG2Wakp4Lf6m7fMk5BkG7aE4PABj5krMNiYQFjy5ZZbXcq8Z7cK` (note: `f001` summary prose had an abbreviated typo `...Z8cK`; the actual on-chain signature ends in `...Z7cK`).
  - Slot: `479272200`, `blockTime`: `1796792787`, `err`: `null`, `fee`: `5000` lamports, `balance_deltas`: `[-5000, 0]`, program: `MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr` only.
  - Signed transaction message (176 bytes) SHA-256: `dbc4b4bb75ad76aac1f9fd4a35b70fba0c630deb193c7e0fb060aa22674aaade` (matches receipt `solana.message_sha256`).

## 2. Measured Read-Only RPC Evidence and Exact Denominators

### A. Primary Sealed-Worker Run (`2026-12-26 08:31Z to 08:33Z`, host `holosol-arch-us1`, endpoint `http://solana.box`)

Source proof file preserved verbatim at `i001_evidence/arrow-20261226T083354Z.txt` (`sha256=40c617b5b2f61c8d15fd26593f047785288d43bc82827a8fa9a14a44457836da`, 66,277 bytes).

| Method / Check | Window (UTC) | Exact Ratio | Upstream Header | Raw Evidence Location |
| :--- | :--- | :--- | :--- | :--- |
| `getSignatureStatuses(searchTransactionHistory=true)` (initial probe) | `08:31:34.904Z` | `0/1` pass (`value=[null]`) | `public-pool` | `i001_evidence/arrow-20261226T083354Z.txt` (CMD #4) |
| `getSignatureStatuses(searchTransactionHistory=true)` (`logs/sigstat_1..5`) | `08:32:00.860Z` to `08:32:07.511Z` | `0/5` pass (`value=[null]`) | `public-pool` (5/5) | `logs/20261226T0832Z/sigstat_{1..5}.{hdr,json}` |
| `getSignatureStatuses(searchTransactionHistory=true)` (`run1/st_1..5`) | `08:33:06.458Z` to `08:33:11.029Z` | `0/5` pass (`value=[null]`) | `public-pool` (5/5) | `logs/20261226T0833Z-run1/st_{1..4}.{hdr,json}` + CMD #7 stdout (`st_5`) |
| **Total `getSignatureStatuses` (`08:31Z to 08:33Z`)** | **`08:31Z to 08:33Z`** | **`0/11` pass (FAIL)** | **`public-pool` (11/11)** | **Preserved negative case** |
| `getTransaction` JSON read-only (`logs/gettx_1..3`, not individually hash-checked) | `08:32:08.822Z` to `08:32:12.852Z` | `3/3` returned slot `479272200`, `err=null`, `fee=5000` | `holosol-fleet` (3/3) | `logs/20261226T0832Z/gettx_{1..3}.{hdr,json}` |
| `getTransaction` base64 standalone hash check (`logs/gettx_b64`) | `08:32:47.556Z` | `1/1` pass (176 B msg `sha256=dbc4b4bb...` MATCH) | `holosol-fleet` (1/1) | `logs/20261226T0832Z/gettx_b64.{hdr,json}` |
| `getTransaction` base64 verifier loop (`run1/tx_1..5`, msg hash + slot + err) | `08:33:07.093Z` to `08:33:11.387Z` | `5/5` pass | `holosol-fleet` (5/5) | `i001_evidence/arrow-20261226T083354Z.txt` (CMD #7 stdout) |
| **Total `getTransaction` (`08:32Z to 08:33Z`)** | **`08:32Z to 08:33Z`** | **`6/6` hash-checked + `3/3` JSON read-only (`9/9` total)** | **`holosol-fleet` (9/9)** | **Corrects `i001` draft's "8/8" conflation** |
| `getEpochInfo` (CMD #1) | `~08:31Z` | `1/1` (`absoluteSlot=486130921`) | `holosol-fleet` | `i001_evidence/arrow-20261226T083354Z.txt` (CMD #1) |
| `getFirstAvailableBlock` | `08:32:14.577Z` | `1/1` (`result=0`) | `holosol-fleet` | `logs/20261226T0832Z/firstblock.{hdr,json}` |
| `minimumLedgerSlot` | `08:32:15.019Z` | `1/1` (`result=486047932` > receipt slot `479272200`) | `holosol-fleet` | `logs/20261226T0832Z/minledger.{hdr,json}` |
| `getBlockTime(479272200)` | `08:32:15.893Z` | `1/1` (`result=1796792787`) | `holosol-fleet` | `logs/20261226T0832Z/blocktime.{hdr,json}` |
| `getHealth` | `08:32:16.721Z` | `1/1` (`result="ok"`) | `holosol-fleet` | `logs/20261226T0832Z/health.{hdr,json}` |
| `getSlot(finalized)` | `08:32:17.273Z` | `1/1` (`result=486131367`) | `public-pool-fresh-getslot` | `logs/20261226T0832Z/slot.{hdr,json}` |

### B. Public-Internet Read-Only Cross-Check (`2026-12-26 15:37Z`, Mac1)

Raw files stored in `logs/20261226T15Z-public-rpc-probe/`:

| Endpoint | `getHealth` | `getSignatureStatuses(history=true)` | `getTransaction(base64)` | Outcome |
| :--- | :--- | :--- | :--- | :--- |
| `http://solana.box` | DNS error (`curl` exit 6) | Not reachable | Not reachable | Public DNS fails (`Could not resolve host: solana.box`) |
| `https://api.mainnet-beta.solana.com` | `1/1` (`"ok"`) | `1/1` (`finalized`, slot `479272200`, `err=null`) | `1/1` (slot `479272200`, 176 B msg `sha256` MATCH) | Archival public mainnet RPC confirms both methods |
| `https://solana-rpc.publicnode.com` | `1/1` (`"ok"`) | `0/1` (`value=[null]`, `apiVersion=4.5.2`) | `0/1` (`result=null`) | Non-archival public RPC fails historical read |

## 3. Preserved Failed and Negative Cases

1. **`solana.box` routing failure (`0/11` `getSignatureStatuses`):** Every `getSignatureStatuses(..., {"searchTransactionHistory": true})` call through `http://solana.box` between `08:31:34Z` and `08:33:11Z` was routed to `x-proxy-upstream: public-pool` and returned `value: [null]` (`apiVersion: 4.5.2`). Because `solana.box` routed history signature lookups to a non-archival pool instead of `holosol-fleet`, a finalized mainnet transaction reads as unknown.
2. **Non-archival public RPC silent miss (`0/1` status, `0/1` tx on `solana-rpc.publicnode.com`):** At `15:37Z`, `https://solana-rpc.publicnode.com` returned HTTP 200 `"ok"` on `getHealth`, then returned HTTP 200 `value: [null]` on `getSignatureStatuses` and HTTP 200 `result: null` on `getTransaction`. A naive verifier treating HTTP 200 + `getHealth == "ok"` as sufficient without verifying historical retention fails silently.
3. **Ledger window vs archive split (`minimumLedgerSlot > receipt slot`):** On `solana.box` (`holosol-fleet`), `minimumLedgerSlot` returned `486047932` (6,775,732 slots above receipt slot `479272200`), even though `getFirstAvailableBlock` returned `0` and `getTransaction` resolved the historical transaction from archive.
4. **Non-public hostname in original verifier (`http://solana.box`):** `http://solana.box` does not resolve on public DNS (`curl: (6) Could not resolve host: solana.box`). The original worker script `i001_evidence/20261226T083354Z-verify.sh` therefore cannot run unmodified outside the `holosol-arch-us1` environment. The portable root `verify.sh` defaults to `https://api.mainnet-beta.solana.com` while keeping `RPC` overridable for `http://solana.box` or non-archival negative tests.
5. **Original `i001` worker draft overstatement and export cap:**
   - `i001_evidence/20261226T083354Z-GAP-AUDIT-O-H2.md` reported `getTransaction: 8/8 pass`, conflating 5/5 hash-checked `run1` base64 calls with 3/3 non-hash-checked JSON calls (`logs/gettx_1..3`) while omitting `logs/gettx_b64`. The exact breakdown is `6/6` base64 hash-checked (`1/1` `logs/gettx_b64` + `5/5` `run1/tx_1..5`) plus `3/3` JSON read-only (`logs/gettx_1..3`), `9/9` total.
   - `i001_evidence/20261226T083354Z-MANIFEST.sha256` listed 54 files inside the sealed worker box (`/work/out/`), of which 40 files were exported verbatim into `arrow-20261226T083354Z.txt` plus `verify.sh` in `COMMAND #7` (41 byte-exact files preserved here; 29/29 of `logs/` and 9/23 of `run1/`). The remaining 14 `run1` files (`run1/st_5.{hdr,json}`, `run1/summary.txt`, `run1/transcript.txt`, `run1/tx_{1..5}.{hdr,json}`) were truncated past the proof-file export cap and are NOT reconstructed or fabricated here. Their stdout transcript and summary counts remain verbatim in `COMMAND #7` of `i001_evidence/arrow-20261226T083354Z.txt`.
6. **Intake `reassess_at` SLA miss:** Triage contract `reassess_at` was `2026-12-26T07:47:39Z`. `i001`'s first probe ran at `~08:31Z` (over 43 minutes late), so `reassess_at` was missed.

## 4. Acceptance Criteria Status and Explicit Gap vs Tier-3 Scale

### Current Score: `1/2` (Not Promoted)

- **What is met today (gap-audit baseline):**
  1. Primary sources (`gist 6bc859e2 @ 43247b0c`, head `abcbd5e7`, `HF staccs/triple-node @ 5a9774ee`) inventoried and digest-pinned.
  2. Solana mainnet receipt `2tS3kRNd...Z7cK` verified read-only via raw logged RPC responses (176-byte signed message SHA-256 `dbc4b4bb...`, slot `479272200`, `err=null`, fee `5000`, Memo program only).
  3. Failed and negative cases (`solana.box` `0/11` `getSignatureStatuses`, `publicnode` `0/1` non-archival read, `solana.box` public DNS miss, `i001` export truncation, `reassess_at` miss) preserved honestly.
  4. Pinned public directory, `MANIFEST.sha256`, and reproducible read-only `verify.sh` published.
- **Why the score stays `1/2` (what is still missing for an honest `2/2` on `O-H2`):**
  - No outage transcript exists.
  - No offline-boot transcript exists.
  - No archive-replay transcript exists.
  - No multi-host failover transcript with measured gap timings and complete-check ratios exists.

### Explicit Gap vs Tier-3 Scale (`H2` Outage Resilience Axis Target)

| Tier-3 Axis Requirement | Current State | Concrete Gap to Close |
| :--- | :--- | :--- |
| **1. Offline cold-boot transcript** | Missing (`0` runs) | Boot verifier / node in an airgapped or network-disabled container/host, verify local archive + receipts deterministically, and publish raw boot + verification logs. |
| **2. Archive replay with gap timings** | Missing (`0` runs) | Replay historical slots/observations from local archive (e.g. HoloSol E8-LZ4 archive or local snapshot), recording start/end UTC timestamps, missing-slot count, replay throughput, and recovery time objective (RTO). |
| **3. Multi-host failover with fault injection** | Missing (`0` runs; `i001` measured 1 proxy path `solana.box`, `i002` probed 2 public RPCs sequentially without failover) | Run `>= 3` independent observer hosts/backends simultaneously, inject a real primary-observer outage (kill process or blackhole route), capture exact outage-detection latency, failover gap timing in ms/s, and post-failover complete-check ratio (`pass/total`) across surviving hosts. |
| **4. Multi-observer cryptographic anchoring** | Missing (`0` multi-observer anchors; HF Space is `"Synthetic public demo only"`, O row links unsigned EVM demo) | Have independent observers sign and cross-anchor observations (with fixed `solana.box` routing for `getSignatureStatuses(searchTransactionHistory=true)` to `holosol-fleet` instead of `public-pool`), and verify `N/N` quorum agreement across hosts before and after outage recovery. |

## 5. Reproducible Read-Only Verification Commands

Zero private keys, zero signing, zero on-chain transactions, zero funds spent.

```bash
# 1. Verify every file in this artifact against MANIFEST.sha256
sha256sum -c MANIFEST.sha256

# 2. Offline-only verification (manifest + arrow proof + archived 08:32Z tx & negative cases)
OFFLINE_ONLY=1 ./verify.sh

# 3. Full read-only verification against default public Solana mainnet RPC (N=3 rounds)
./verify.sh

# 4. Reproduce the non-archival public RPC negative case (expected non-zero exit, 0/3)
RPC=https://solana-rpc.publicnode.com N=3 ./verify.sh /tmp/o-h2-publicnode-neg
```
