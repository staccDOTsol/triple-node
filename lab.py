#!/usr/bin/env python3
import argparse, copy, contextlib, json, os, pathlib, re, secrets, socket, subprocess, sys, time, urllib.request
from receipt import ANCHOR, B58, Model, binding, encode, source, standard
ROOT=pathlib.Path(__file__).resolve().parent

class Btc:
    def __init__(self, cli, data, port, home):
        self.argv=[str(cli),"-regtest",f"-datadir={data}",f"-rpcport={port}"]
        self.env={**os.environ,"HOME":str(home)}
    def call(self, method,*args):
        args=[json.dumps(x,separators=(",",":")) if isinstance(x,(dict,list,bool)) else str(x) for x in args]
        p=subprocess.run(self.argv+[method]+args,env=self.env,capture_output=True,text=True,timeout=120)
        if p.returncode: raise RuntimeError(p.stderr.strip())
        try: return json.loads(p.stdout)
        except ValueError: return p.stdout.strip()
    def genesis(self): return self.blockid(0)
    def height(self): return self.call("getblockcount")
    def blockid(self,h): return self.call("getblockhash",h)
    def header(self,h): return self.call("getblockheader",h,False)

class Holo:
    def __init__(self,port,ledger):
        self.port=port
        self.ledger=ledger
    def rpc(self,method,*params):
        req=urllib.request.Request(f"http://127.0.0.1:{self.port}",json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(),{"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=2) as f: data=json.load(f)
        if "error" in data: raise RuntimeError(data["error"])
        return data["result"]
    def genesis(self): return self.rpc("getGenesisHash")
    def height(self): return self.rpc("getSlot",{"commitment":"finalized"})
    def lookup(self,slot):
        if slot>self.height(): return None
        block=self.rpc("getBlock",slot,{"commitment":"finalized","transactionDetails":"none","rewards":False})
        if not block: return None
        # A frozen-bank hash is not the public Solana blockhash. Match associated block hash
        # against the RPC's finalized block. Fail closed if the local log is absent or ambiguous.
        pattern=rf"bank frozen: {slot} hash: ([1-9A-HJ-NP-Za-km-z]+) signature_count: \d+ last_blockhash: ([1-9A-HJ-NP-Za-km-z]+)"
        entries=set(re.findall(pattern,(self.ledger/"validator.log").read_text(errors="replace")))
        matches={bank for bank,blockhash in entries if blockhash==block["blockhash"]}
        if len(matches)!=1: return None
        return (matches.pop(),block["blockhash"])

def require(ok,reason):
    if not ok: raise RuntimeError(reason)

def eventually(fn,procs,seconds=45):
    end=time.monotonic()+seconds
    last=None
    while time.monotonic()<end:
        for process,log in procs:
            if process.poll() is not None:
                raise RuntimeError(f"{log.name} exited {process.returncode}: "+log.read_text(errors="replace")[-1800:])
        try:
            x=fn()
            if x: return x
        except (OSError,RuntimeError,ValueError) as e: last=e
        time.sleep(.25)
    raise RuntimeError(f"timed out; last error: {last}")

def has_anchor(q,txid,block,expected):
    height=q.call("getblockheader",block)["height"]
    if q.blockid(height)!=block: return False
    txs=q.call("getblock",block,2)["tx"]
    script=(b"\x6a"+bytes([len(expected)])+expected).hex()
    return any(t["txid"]==txid and any(v["scriptPubKey"]["hex"]==script for v in t["vout"]) for t in txs)

def run(work,base,holo_bin,mode,batch_demo=False):
    # mkdir without exist_ok: never reuse a ledger, wallet, port identity, or challenge.
    work.mkdir(mode=0o700,parents=True)
    for name in ("btc","qwc","sol"): (work/name).mkdir(mode=0o700)
    procs=[]
    with contextlib.ExitStack() as stack:
        def start(name,argv,extras=None):
            log=work/(name+".log")
            f=stack.enter_context(log.open("wb"))
            p=subprocess.Popen([str(a) for a in argv],env={**os.environ,"HOME":str(work),**(extras or {})},stdout=f,stderr=f)
            def stop():
                if p.poll() is None:
                    p.terminate()
                    try:p.wait(timeout=8)
                    except subprocess.TimeoutExpired:p.kill();p.wait()
            stack.callback(stop)
            procs.append((p,log))
        for name,binary,port in [("btc",ROOT/"bin/btc/bitcoind",base),("qwc",ROOT/"bin/qwc/bin/qwencoind",base+1)]:
            start(name,[binary,"-regtest",f"-datadir={work/name}",f"-rpcport={port}","-rpcbind=127.0.0.1","-listen=0","-connect=0","-dnsseed=0","-discover=0","-printtoconsole=1","-dbcache=32","-keypool=4","-fallbackfee=0.00020000","-keypool=4"])
        btc=Btc(ROOT/"bin/btc/bitcoin-cli",work/"btc",base,work)
        q=Btc(ROOT/"bin/qwc/bin/qwencoin-cli",work/"qwc",base+1,work)
        h=Holo(base+2,work/"sol")
        eventually(lambda:btc.genesis() and q.genesis(),procs)
        for n in (btc,q): n.call("createwallet","receipt-lab")
        a=btc.call("getnewaddress")
        mined=btc.call("generatetoaddress",6 if batch_demo else 3,a)
        print(json.dumps({"bitcoin_fresh_blocks":mined,"qwc_fresh_height":q.height()}),flush=True)
        model=Model(ROOT/"bin/qwc/exec/libqsha.so")
        require(model(b"abc")[0]==standard(b"abc"),"known SHA-256 vector")
        qaddr=q.call("getnewaddress")
        rewarded=q.call("generatetoaddress",101,qaddr)
        require(len(rewarded)==101,"Qwencoin could not mine 101 fresh blocks")
        if mode=="partial":
            print(json.dumps({"mode":"partial","bitcoin_height":btc.height(),"qwencoin_height":q.height(),"model_vector":"PASS","not_tested":"HoloSol and combined receipt"}),flush=True)
            return
        if mode=="full":
            start("sol",[holo_bin,"--quiet","--ledger",work/"sol","--rpc-port",base+2,"--faucet-port",base+4,"--gossip-port",base+5,"--bind-address","127.0.0.1","--dynamic-port-range",f"{base+10}-{base+70}"],{"RUST_LOG":"info","RAYON_NUM_THREADS":"4"})
        def finalized():
            slot=h.height()
            sol=h.lookup(slot) if slot>0 else None
            return (slot,sol) if sol else None
        solslot,(solbank,solblock)=eventually(finalized,procs,100)
        r={"lab":secrets.token_hex(32),"btc_genesis":btc.genesis(),"btc_height":1,
           "btc_header":btc.header(mined[0]),"sol_genesis":h.genesis(),"sol_slot":solslot,"sol_bank":solbank,"sol_block":solblock}
        if batch_demo:
            batch_path,proof_path,rows_path=work/"batch.json",work/"member-proof.json",work/"batch-input.json"
            rows=[dict(r,lab=secrets.token_hex(32),btc_height=i,btc_header=btc.header(mined[i-1])) for i in range(1,5)]
            rows_path.write_text(json.dumps(rows))
            argv=[sys.executable,str(ROOT/"batch.py")]
            subprocess.run(argv+["build",str(rows_path),str(batch_path),"--network","regtest",
                "--btc-cli",str(ROOT/"bin/btc/bitcoin-cli"),"--btc-datadir",str(work/"btc"),
                "--btc-rpc-port",str(base),"--holo-ledger",str(work/"sol"),
                "--holo-rpc-port",str(base+2),"--qsha-library",str(ROOT/"bin/qwc/exec/libqsha.so")],check=True)
            obj=json.loads(batch_path.read_text())
            body=bytes.fromhex(obj["anchor_payload"])
            rawtx=q.call("createrawtransaction",[],[{"data":body.hex()}])
            funded=q.call("fundrawtransaction",rawtx)["hex"]
            signed=q.call("signrawtransactionwithwallet",funded)
            require(signed["complete"],"test batch wallet failed to sign")
            txid=q.call("sendrawtransaction",signed["hex"])
            block=q.call("generatetoaddress",1,qaddr)[0]
            require(has_anchor(q,txid,block,body),"Qwencoin batch script inclusion")
            subprocess.run(argv+["prove",str(batch_path),"1",str(proof_path)],check=True)
            subprocess.run(argv+["verify",str(proof_path),"--expected-payload",body.hex()],check=True)
            proof=json.loads(proof_path.read_text());proof["receipt"]["sol_slot"]+=1
            altered=work/"invalid-proof.json";altered.write_text(json.dumps(proof))
            failure=subprocess.run(argv+["verify",str(altered),"--expected-payload",body.hex()],capture_output=True,text=True)
            require(failure.returncode==1 and "does not match" in failure.stderr,"modified proof not rejected")
            summary={k:obj[k] for k in ("version","count","root","anchor_payload","model_tokens")}
            summary.update({"qwc_height":q.height(),"qwc_txid":txid,"qwc_block":block,
                            "proof_siblings":len(proof["siblings"]),"altered_proof":"rejected"})
            (work/"batch-run-proof.json").write_text(json.dumps(summary,indent=2)+"\n")
            print(json.dumps(summary,indent=2),flush=True)
            return
        raw=encode(r)
        digest=standard(raw)
        require(source(r,btc,h),"canonical source check")
        same,tokens=binding(r,digest,model)
        require(same,"digest parity")
        script_payload=(ANCHOR+digest)
        rawtx=q.call("createrawtransaction",[],[{"data":script_payload.hex()}])
        funded=q.call("fundrawtransaction",rawtx)["hex"]
        signed=q.call("signrawtransactionwithwallet",funded)
        require(signed["complete"],"test wallet failed to sign")
        txid=q.call("sendrawtransaction",signed["hex"])
        block=q.call("generatetoaddress",1,qaddr)[0]
        require(has_anchor(q,txid,block,script_payload),"Qwencoin script inclusion")
        altered=copy.deepcopy(r)
        altered["sol_bank"]=solbank[:-1]+B58[(B58.index(solbank[-1])+1)%58]
        require(not binding(altered,digest,model)[0],"tampered receipt unexpectedly matched")
        require(binding(altered,standard(encode(altered)),model)[0],"counterexample not correctly hashed")
        require(not source(altered,btc,h),"noncanonical receipt passed sources")
        proof={"receipt":r,"digest":digest.hex(),"circuit_tokens":tokens,"bytes":len(raw),
               "qwc_txid":txid,"qwc_block":block,"qwc_height":q.height(),
               "checks":["source validation","circuit parity","confirmed OP_RETURN","tampered commitment rejected","rehash of false claim accepted by hash check and rejected by source check"]}
        (work/"proof.json").write_text(json.dumps(proof,indent=2)+"\n")
        print(json.dumps(proof,indent=2),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--work",type=pathlib.Path,required=True)
    p.add_argument("--port-base",type=int,default=29100)
    p.add_argument("--holosol-validator",type=pathlib.Path,default=ROOT/"bin/holo/solana-test-validator")
    p.add_argument("--mode",choices=["partial","full"],default="full")
    p.add_argument("--batch-demo",action="store_true",help="anchor and prove a batch on fresh offline regtest nodes")
    a=p.parse_args()
    require(not a.batch_demo or a.mode=="full","batch demo requires all three test nodes")
    require(1024<=a.port_base<=65000,"port base out of range")
    run(a.work.resolve(),a.port_base,a.holosol_validator.resolve(),a.mode,a.batch_demo)
