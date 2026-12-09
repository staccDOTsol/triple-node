#!/usr/bin/env python3
"""Fresh offline regtest only. Never opens any existing wallet or datadir."""
import argparse, concurrent.futures, json, os, pathlib, subprocess, tempfile
from contextlib import ExitStack
import sys
KIT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(KIT.parent))
from lab import Btc, eventually, has_anchor, ROOT
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def run(work,base):
    work.mkdir(mode=0o700)
    def cli(*args,fail=False):
        p=subprocess.run(["node",str(KIT/"happ.mjs"),*[str(x) for x in args]],capture_output=True,text=True,timeout=20)
        require((p.returncode==1 and "hApp receipt rejected:" in p.stderr) if fail else p.returncode==0,p.stderr or "unexpected CLI outcome")
        return p.stdout.strip()
    with tempfile.TemporaryDirectory(prefix="happ-ephemeral-") as td:
        private=pathlib.Path(td)/"signing.key"
        public=work/"public.pem"
        cli("keygen",private,public)
        items=[]
        for j in range(3):
            entry=work/f"entry-{j}.txt"; entry.write_text(f"Synthetic hApp entry {j}\n")
            signed=work/f"signed-{j}.json"; cli("sign","demo.happ","epoch-1",private,entry,signed); items.append((entry,signed))
        manifest=work/"manifest.json"
        anchor=cli("batch","demo.happ","epoch-1",public,manifest,*(s for _,s in items))
    body=bytes.fromhex(anchor); require(len(body)==36 and body[:4]==b"HAP1","wrong anchor format")
    cli("payload",manifest,work/"checkpoint.bin")
    require((work/"checkpoint.bin").read_bytes()==body,"binary checkpoint mismatch")
    source_by_digest={json.loads(s.read_text())["entry_sha256"]:e for e,s in items}
    checks=[]
    for i in range(3):
        proof=work/f"proof-{i}.json"; cli("prove",manifest,i,public,proof)
        doc=json.loads(proof.read_text())
        entry=source_by_digest[doc["entry"]["entry_sha256"]]
        cli("verify",proof,entry,public,anchor)
        changed=work/f"changed-{i}.txt"; changed.write_text("modified")
        cli("verify",proof,changed,public,anchor,fail=True)
        cli("verify",proof,entry,public,"48415031"+"00"*32,fail=True)
        doc["entry"]["signature"]="00"*3309
        bad=work/f"bad-signature-{i}.json";bad.write_text(json.dumps(doc))
        cli("verify",bad,entry,public,anchor,fail=True)
        checks.append({"index":i,"original":entry.name,"valid":True,"tampering_rejected":True,"wrong_checkpoint_rejected":True,"bad_signature_rejected":True})
    procs=[]
    with ExitStack() as stack:
        peers={}
        def finish(p):
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=8)
                except subprocess.TimeoutExpired:p.kill();p.wait()
        for offset,(name,kind,binary,client) in enumerate([("btc","Bitcoin","bin/btc/bitcoind","bin/btc/bitcoin-cli"),("qwc","Qwencoin","bin/qwc/bin/qwencoind","bin/qwc/bin/qwencoin-cli")]):
            datadir=work/name;datadir.mkdir(mode=0o700)
            log=work/(name+".log"); f=stack.enter_context(log.open("wb"))
            port=base+offset
            p=subprocess.Popen([str(ROOT/binary),"-regtest",f"-datadir={datadir}",f"-rpcport={port}","-rpcbind=127.0.0.1","-listen=0","-connect=0","-dnsseed=0","-discover=0","-printtoconsole=1","-dbcache=32","-keypool=4","-fallbackfee=0.00020000"],env={**os.environ,"HOME":str(work)},stdout=f,stderr=f)
            procs.append((p,log)); stack.callback(finish,p)
            peers[kind]=Btc(ROOT/client,datadir,port,work)
        def anchor_one(item):
            kind,n=item
            eventually(lambda:n.genesis(),procs)
            require(n.call("getblockchaininfo")["chain"]=="regtest" and n.height()==0,"not a new regtest chain")
            n.call("createwallet","happ-test-only")
            addr=n.call("getnewaddress")
            require(len(n.call("generatetoaddress",101,addr))==101,"test funding did not mature")
            raw=n.call("createrawtransaction",[],[{"data":anchor}])
            funded=n.call("fundrawtransaction",raw)["hex"]; signed=n.call("signrawtransactionwithwallet",funded)
            require(signed["complete"],"test transaction signing failed")
            txid=n.call("sendrawtransaction",signed["hex"]); block=n.call("generatetoaddress",1,addr)[0]
            require(has_anchor(n,txid,block,body),"payload not present in verified block")
            require(not has_anchor(n,txid,block,b"HAP1"+bytes(32)),"wrong anchor accepted")
            proof=n.call("gettxoutproof",[txid],block)
            require(n.call("verifytxoutproof",proof)==[txid],"transaction inclusion proof failed")
            return {"chain":kind,"network":"regtest","genesis":n.genesis(),"height":n.height(),"block":block,"txid":txid,"tx_inclusion_proof":proof,"transaction":n.call("getrawtransaction",txid,False,block),"matches_payload":True}
        with concurrent.futures.ThreadPoolExecutor(2) as pool: anchors=list(pool.map(anchor_one,peers.items()))
    report={"version":"happ-regtest-demo/1","scope":"synthetic entries on isolated regtest; not a public timestamp or an app deployment","signature":"ML-DSA-65","payload_hex":anchor,"entry_checks":checks,"anchors":anchors,"public_broadcast":False,"opentimestamps_calendar_used":False}
    (work/"results.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({**report,"anchors":[{k:v for k,v in a.items() if k not in ("tx_inclusion_proof","transaction")} for a in anchors]},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--work",type=pathlib.Path,required=True);p.add_argument("--port-base",type=int,default=32247)
    a=p.parse_args();require(1024<=a.port_base<=65534,"port base out of range");run(a.work.resolve(),a.port_base)
