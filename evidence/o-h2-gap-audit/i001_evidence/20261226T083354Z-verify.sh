#!/usr/bin/env bash
# O-H2 verifier: re-reads Triple Node Solana receipt via an RPC, N rounds, logs raw responses + upstream.
# usage: RPC=http://solana.box N=5 ./verify.sh OUTDIR
set -u; RPC=${RPC:-http://solana.box}; N=${N:-5}; D=${1:-run}; mkdir -p "$D"
REV=5a9774ee9491750ddeb8172be6785348ac824262
S=2tS3kRNdYGKRLUy2xwHseo4jp4yAKTUgPoDS1EG2Wakp4Lf6m7fMk5BkG7aE4PABj5krMNiYQFjy5ZZbXcq8Z7cK
WANT=dbc4b4bb75ad76aac1f9fd4a35b70fba0c630deb193c7e0fb060aa22674aaade
curl -s -L -o "$D/mainnet-status.json" "https://huggingface.co/spaces/staccs/triple-node/resolve/$REV/happ/receipts/mainnet-status.json"
echo "receipt_sha256 $(sha256sum "$D/mainnet-status.json"|cut -d' ' -f1) expect 8029391ec580a01383019a79e0a3a5d9a8d393e404939219ff2fbab490fb8909" | tee "$D/summary.txt"
pass_st=0; pass_tx=0; fail_st=0; fail_tx=0
for i in $(seq 1 "$N"); do
 for m in st tx; do
  if [ $m = st ]; then B="{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"getSignatureStatuses\",\"params\":[[\"$S\"],{\"searchTransactionHistory\":true}]}"
  else B="{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"getTransaction\",\"params\":[\"$S\",{\"encoding\":\"base64\",\"maxSupportedTransactionVersion\":0,\"commitment\":\"finalized\"}]}"; fi
  ts=$(date -u +%FT%T.%3NZ); t0=$(date +%s%3N)
  curl -s -m 20 -D "$D/${m}_$i.hdr" -o "$D/${m}_$i.json" "$RPC" -H 'content-type: application/json' -d "$B"
  ms=$(( $(date +%s%3N)-t0 )); up=$(grep -i '^x-proxy-upstream' "$D/${m}_$i.hdr"|tr -d '\r'|cut -d' ' -f2)
  if [ $m = st ]; then ok=$(jq -r '(.result.value[0].confirmationStatus=="finalized" and .result.value[0].err==null)' "$D/${m}_$i.json" 2>/dev/null)
  else ok=$(python3 -I -c '
import json,sys,hashlib,base64
r=json.load(open(sys.argv[1])).get("result")
if not r: print("false"); sys.exit()
raw=base64.b64decode(r["transaction"][0]); m=raw[1+64*raw[0]:]
print(str(hashlib.sha256(m).hexdigest()==sys.argv[2] and r["slot"]==479272200 and r["meta"]["err"] is None).lower())' "$D/${m}_$i.json" "$WANT"); fi
  [ "$ok" = true ] && eval pass_$m=\$\(\(pass_$m+1\)\) || eval fail_$m=\$\(\(fail_$m+1\)\)
  echo "$ts $m round=$i ms=$ms upstream=${up:-none} pass=$ok" | tee -a "$D/transcript.txt"
 done
done
echo "getSignatureStatuses pass=$pass_st/$N ; getTransaction(msg_sha256+slot+err) pass=$pass_tx/$N" | tee -a "$D/summary.txt"
echo "upstreams:"; grep -h -i '^x-proxy-upstream' "$D"/*.hdr | tr -d '\r' | sort | uniq -c | tee -a "$D/summary.txt"
