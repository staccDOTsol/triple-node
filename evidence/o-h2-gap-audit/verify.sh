#!/usr/bin/env bash
# O-H2 read-only verifier (no keys, no signing, no transactions, no fund spending).
# Verifies:
#   1) Offline SHA-256 manifest, arrow proof digest, and archived 2026-12-26 08:31-08:33Z logs.
#   2) Live pinned gist + HF Space receipt digests and N read-only Solana RPC rounds.
#
# Usage:
#   ./verify.sh [OUTDIR]
#   OFFLINE_ONLY=1 ./verify.sh
#   RPC=https://api.mainnet-beta.solana.com N=3 ./verify.sh /tmp/o-h2-run
#   RPC=https://solana-rpc.publicnode.com N=3 ./verify.sh /tmp/o-h2-neg
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OFFLINE_ONLY="${OFFLINE_ONLY:-0}"
RPC="${RPC:-https://api.mainnet-beta.solana.com}"
N="${N:-3}"
SLEEP_SEC="${SLEEP_SEC:-1}"
OUTDIR="${1:-}"

GIST_ID="6bc859e24401e5973961f4e51ff5cbc6"
GIST_REV="43247b0cc166738481a02245e4c1250d9262ce0c"
GIST_EXP_SHA="bfc6ce7573e8621950deb0e9ffadacadd31706c5542f2cb0a1877f90268c24c4"
HF_REV="5a9774ee9491750ddeb8172be6785348ac824262"
RECEIPT_SHA="8029391ec580a01383019a79e0a3a5d9a8d393e404939219ff2fbab490fb8909"
ARROW_SHA="40c617b5b2f61c8d15fd26593f047785288d43bc82827a8fa9a14a44457836da"
SOL_SIG="2tS3kRNdYGKRLUy2xwHseo4jp4yAKTUgPoDS1EG2Wakp4Lf6m7fMk5BkG7aE4PABj5krMNiYQFjy5ZZbXcq8Z7cK"
SOL_SLOT="479272200"
SOL_MSG_SHA="dbc4b4bb75ad76aac1f9fd4a35b70fba0c630deb193c7e0fb060aa22674aaade"
MEMO_PROG="MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"

if command -v sha256sum >/dev/null 2>&1; then
  SHA_CHECK=(sha256sum -c)
elif command -v shasum >/dev/null 2>&1; then
  SHA_CHECK=(shasum -a 256 -c)
else
  echo "FAIL: neither sha256sum nor shasum found" >&2
  exit 2
fi

echo "== Phase 1: Offline manifest and archived 2026-12-26 08:31-08:33Z checks =="
(
  cd "$SCRIPT_DIR"
  "${SHA_CHECK[@]}" MANIFEST.sha256 --quiet
)
python3 -I - "$SCRIPT_DIR" "$ARROW_SHA" "$RECEIPT_SHA" "$SOL_SLOT" "$SOL_MSG_SHA" "$MEMO_PROG" <<'PY'
import base64, hashlib, json, pathlib, sys

root = pathlib.Path(sys.argv[1])
want_arrow, want_receipt, want_slot, want_msg_sha, want_memo = (
    sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5], sys.argv[6]
)

# 1. Verify exact 1:1 coverage of MANIFEST.sha256 over all files in root
manifest_entries = {}
for line in (root / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines():
    if line.strip():
        h, rel = line.split("  ", 1)
        manifest_entries[rel] = h

disk_files = sorted(
    p.relative_to(root).as_posix()
    for p in root.rglob("*")
    if p.is_file() and p.name != "MANIFEST.sha256"
)
man_files = sorted(manifest_entries.keys())
if disk_files != man_files:
    extra = sorted(set(disk_files) - set(man_files))
    missing = sorted(set(man_files) - set(disk_files))
    raise SystemExit(f"FAIL: manifest coverage mismatch extra={extra} missing={missing}")
print(f"manifest_ok files={len(man_files)}/{len(disk_files)}")

# 2. Verify arrow proof sha256
arrow_file = root / "i001_evidence" / "arrow-20261226T083354Z.txt"
got_arrow = hashlib.sha256(arrow_file.read_bytes()).hexdigest()
assert got_arrow == want_arrow, f"arrow sha256 mismatch: {got_arrow}"
print(f"arrow_proof_ok sha256={got_arrow}")

# 3. Verify archived 08:32Z base64 getTransaction + JSON program/balance check
b64_doc = json.loads((root / "logs" / "20261226T0832Z" / "gettx_b64.json").read_text(encoding="utf-8"))["result"]
json_doc = json.loads((root / "logs" / "20261226T0832Z" / "gettx_1.json").read_text(encoding="utf-8"))["result"]
raw = base64.b64decode(b64_doc["transaction"][0])
msg = raw[1 + 64 * raw[0]:]
msg_sha = hashlib.sha256(msg).hexdigest()
keys = json_doc["transaction"]["message"]["accountKeys"]
progs = [keys[ix["programIdIndex"]] for ix in json_doc["transaction"]["message"]["instructions"]]
deltas = [post - pre for post, pre in zip(b64_doc["meta"]["postBalances"], b64_doc["meta"]["preBalances"])]
assert b64_doc["slot"] == want_slot, f"slot={b64_doc['slot']}"
assert b64_doc["meta"]["err"] is None, f"err={b64_doc['meta']['err']}"
assert b64_doc["meta"]["fee"] == 5000, f"fee={b64_doc['meta']['fee']}"
assert deltas == [-5000, 0], f"deltas={deltas}"
assert progs == [want_memo], f"progs={progs}"
assert len(msg) == 176 and msg_sha == want_msg_sha, f"len={len(msg)} sha={msg_sha}"
print(f"archived_0832Z_gettx_ok slot={b64_doc['slot']} msg_bytes={len(msg)} msg_sha256={msg_sha} fee=5000 progs={progs}")

# 4. Verify preserved archived 08:32Z negative cases (5/5 public-pool null)
neg_hits = 0
for i in range(1, 6):
    hdr = (root / "logs" / "20261226T0832Z" / f"sigstat_{i}.hdr").read_text(encoding="utf-8", errors="replace").lower()
    js = json.loads((root / "logs" / "20261226T0832Z" / f"sigstat_{i}.json").read_text(encoding="utf-8"))
    if "x-proxy-upstream: public-pool" in hdr and js.get("result", {}).get("value") == [None]:
        neg_hits += 1
assert neg_hits == 5, f"archived negative sigstat mismatch: {neg_hits}/5"
print(f"archived_0832Z_negative_sigstat_preserved={neg_hits}/5 (upstream=public-pool value=[null])")

# 5. Verify archived pinned HF Space receipt
rec_path = root / "logs" / "20261226T0833Z-run1" / "mainnet-status.json"
rec_sha = hashlib.sha256(rec_path.read_bytes()).hexdigest()
rec_obj = json.loads(rec_path.read_text(encoding="utf-8"))
assert rec_sha == want_receipt, f"archived receipt sha256={rec_sha}"
assert rec_obj.get("scope") == "Synthetic public demo only", f"scope={rec_obj.get('scope')}"
print(f"archived_hf_receipt_ok sha256={rec_sha} scope={rec_obj['scope']!r}")
PY

if [ "$OFFLINE_ONLY" = "1" ]; then
  echo "OFFLINE_ONLY=1 complete: PASS"
  exit 0
fi

if [ -z "$OUTDIR" ]; then
  OUTDIR="$(mktemp -d "${TMPDIR:-/tmp}/o-h2-verify.XXXXXX")"
else
  mkdir -p "$OUTDIR"
fi

echo "== Phase 2: Live read-only pinned sources and Solana RPC checks (RPC=$RPC N=$N OUTDIR=$OUTDIR) =="
python3 -I - "$OUTDIR" "$RPC" "$N" "$SLEEP_SEC" "$GIST_ID" "$GIST_REV" "$GIST_EXP_SHA" "$HF_REV" "$RECEIPT_SHA" "$SOL_SIG" "$SOL_SLOT" "$SOL_MSG_SHA" <<'PY'
import base64, collections, hashlib, json, pathlib, subprocess, sys, time
from datetime import datetime, timezone

out_dir = pathlib.Path(sys.argv[1])
rpc = sys.argv[2]
rounds = int(sys.argv[3])
sleep_sec = float(sys.argv[4])
gist_id, gist_rev, want_gist_sha = sys.argv[5], sys.argv[6], sys.argv[7]
hf_rev, want_receipt_sha = sys.argv[8], sys.argv[9]
sol_sig, want_slot, want_msg_sha = sys.argv[10], int(sys.argv[11]), sys.argv[12]

summary_lines = []
transcript_lines = []

def now_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

def emit(line, to_summary=False, to_transcript=False):
    print(line)
    if to_summary:
        summary_lines.append(line)
    if to_transcript:
        transcript_lines.append(line)

def fetch_pinned(url, dst_path):
    p = subprocess.run(
        ["curl", "-sS", "-L", "-m", "30", "-o", str(dst_path), "-w", "%{http_code}", url],
        capture_output=True, text=True
    )
    if p.returncode != 0 or p.stdout.strip() != "200":
        raise SystemExit(f"FAIL: fetch {url} rc={p.returncode} http={p.stdout.strip()} err={p.stderr.strip()}")
    return hashlib.sha256(dst_path.read_bytes()).hexdigest()

# 1. Verify pinned gist expanded-capabilities.md
gist_url = f"https://gist.githubusercontent.com/staccDOTsol/{gist_id}/raw/{gist_rev}/expanded-capabilities.md"
gist_sha = fetch_pinned(gist_url, out_dir / "expanded-capabilities.md")
emit(f"gist_expanded_capabilities_sha256 {gist_sha} expect {want_gist_sha}", to_summary=True)
if gist_sha != want_gist_sha:
    raise SystemExit("FAIL: pinned gist expanded-capabilities.md sha256 mismatch")

# 2. Verify pinned HF Space receipt
hf_url = f"https://huggingface.co/spaces/staccs/triple-node/resolve/{hf_rev}/happ/receipts/mainnet-status.json"
rec_path = out_dir / "mainnet-status.json"
rec_sha = fetch_pinned(hf_url, rec_path)
rec_obj = json.loads(rec_path.read_text(encoding="utf-8"))
emit(f"receipt_sha256 {rec_sha} expect {want_receipt_sha} scope={rec_obj.get('scope')!r}", to_summary=True)
if rec_sha != want_receipt_sha or rec_obj.get("scope") != "Synthetic public demo only":
    raise SystemExit("FAIL: pinned HF Space receipt mismatch")

# 3. Live read-only RPC rounds
pass_st = 0
pass_tx = 0
upstreams = collections.Counter()

for i in range(1, rounds + 1):
    for m in ("st", "tx"):
        if m == "st":
            body = {
                "jsonrpc": "2.0", "id": 1, "method": "getSignatureStatuses",
                "params": [[sol_sig], {"searchTransactionHistory": True}],
            }
        else:
            body = {
                "jsonrpc": "2.0", "id": 1, "method": "getTransaction",
                "params": [sol_sig, {"encoding": "base64", "maxSupportedTransactionVersion": 0, "commitment": "finalized"}],
            }
        hdr_path = out_dir / f"{m}_{i}.hdr"
        json_path = out_dir / f"{m}_{i}.json"
        ts = now_utc()
        t0 = time.monotonic()
        p = subprocess.run(
            ["curl", "-sS", "-m", "20", "-D", str(hdr_path), "-o", str(json_path),
             rpc, "-H", "content-type: application/json", "-d", json.dumps(body)],
            capture_output=True, text=True
        )
        ms = int((time.monotonic() - t0) * 1000)

        upstream = "none"
        http_status = f"curl_rc={p.returncode}"
        if hdr_path.exists() and hdr_path.stat().st_size:
            hlines = hdr_path.read_text(encoding="utf-8", errors="replace").splitlines()
            if hlines:
                http_status = hlines[0].strip()
            for hl in hlines:
                low = hl.lower()
                if low.startswith("x-proxy-upstream:") or low.startswith("x-rpc-node:"):
                    upstream = hl.split(":", 1)[1].strip()
                    break
        upstreams[upstream] += 1

        ok = False
        detail = ""
        if p.returncode == 0 and json_path.exists() and json_path.stat().st_size:
            try:
                doc = json.loads(json_path.read_text(encoding="utf-8"))
                if m == "st":
                    val = (doc.get("result") or {}).get("value")
                    item = val[0] if isinstance(val, list) and val else None
                    ok = bool(
                        isinstance(item, dict)
                        and item.get("confirmationStatus") == "finalized"
                        and item.get("err") is None
                        and item.get("slot") == want_slot
                    )
                    detail = f"val={json.dumps(item)}"
                else:
                    r = doc.get("result")
                    if isinstance(r, dict) and r.get("transaction"):
                        raw = base64.b64decode(r["transaction"][0])
                        msg = raw[1 + 64 * raw[0]:]
                        mh = hashlib.sha256(msg).hexdigest()
                        meta = r.get("meta") or {}
                        deltas = [post - pre for post, pre in zip(meta.get("postBalances", []), meta.get("preBalances", []))]
                        ok = bool(
                            r.get("slot") == want_slot
                            and meta.get("err") is None
                            and meta.get("fee") == 5000
                            and deltas == [-5000, 0]
                            and len(msg) == 176
                            and mh == want_msg_sha
                        )
                        detail = f"slot={r.get('slot')} fee={meta.get('fee')} msg_sha256_match={mh == want_msg_sha}"
                    else:
                        detail = f"result={json.dumps(r)} err={json.dumps(doc.get('error'))}"
            except Exception as exc:
                detail = f"parse_err={exc}"
        else:
            detail = f"stderr={p.stderr.strip()}"

        if m == "st" and ok:
            pass_st += 1
        if m == "tx" and ok:
            pass_tx += 1
        emit(
            f"{ts} {m} round={i} ms={ms} http=\"{http_status}\" upstream={upstream} pass={str(ok).lower()} {detail}",
            to_transcript=True,
        )
        if sleep_sec > 0:
            time.sleep(sleep_sec)

emit(f"rpc={rpc}", to_summary=True)
emit(f"getSignatureStatuses pass={pass_st}/{rounds} ; getTransaction(msg_sha256+slot+err+fee) pass={pass_tx}/{rounds}", to_summary=True)
emit("upstreams:", to_summary=True)
for k, v in sorted(upstreams.items()):
    emit(f"  {v} {k}", to_summary=True)

(out_dir / "transcript.txt").write_text("\n".join(transcript_lines) + "\n", encoding="utf-8")
(out_dir / "summary.txt").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

if pass_st != rounds or pass_tx != rounds:
    print(f"LIVE_CHECK_FAILED: st={pass_st}/{rounds} tx={pass_tx}/{rounds}", file=sys.stderr)
    sys.exit(1)
print(f"LIVE_CHECK_PASS: st={pass_st}/{rounds} tx={pass_tx}/{rounds}")
PY
