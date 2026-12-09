#!/usr/bin/env python3
"""Build, prove and verify Triple Node receipt batches. Does not sign or broadcast."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
from collections import defaultdict

from receipt import Model, encode, hx, standard
from lab import Btc, Holo

VERSION = "tnbatch/1"
TAG = b"TNB1"
MAX_LEAVES = 65536
MAX_INPUT = 40 * 1024 * 1024
BTC_MAIN = "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f"
SOL_MAIN = "5eykt4UsFv8P8NJdTREpY1vzqKqZKvdpKuc147dw2N9d"
NETWORK = {"mainnet": b"\x01", "regtest": b"\x02"}

class BatchError(Exception):
    pass

def require(good, message):
    if not good:
        raise BatchError(message)

def leaf(receipt):
    return standard(b"\x00\x01" + encode(receipt))

def parent(a, b):
    return standard(b"\x01" + a + b)

def anchor_preimage(network, count, root):
    require(network in NETWORK, "unsupported batch network")
    require(type(count) is int and 1 <= count <= MAX_LEAVES, "invalid leaf count")
    return b"TripleNode/batch/v1\x00" + NETWORK[network] + struct.pack(">I", count) + root

def merkle(leaves):
    require(1 <= len(leaves) <= MAX_LEAVES, "batch must contain 1 to 65,536 receipts")
    out = [list(leaves)]
    while len(out[-1]) > 1:
        row = out[-1]
        out.append([parent(row[i], row[i+1] if i+1<len(row) else row[i]) for i in range(0,len(row),2)])
    return out

def tree_and_rows(receipts):
    require(isinstance(receipts,list) and 1 <= len(receipts) <= MAX_LEAVES, "invalid receipt list")
    rows = sorted(((leaf(r), r) for r in receipts), key=lambda a:a[0])
    leaves = [a[0] for a in rows]
    require(len(set(leaves)) == len(leaves), "duplicate receipt")
    return merkle(leaves),[r for _,r in rows]

def build(receipts, network, gate, model):
    tree, rows = tree_and_rows(receipts)
    gate(rows, network)  # Must raise before emitting anything if evidence is absent.
    root = tree[-1][0]
    msg = anchor_preimage(network,len(rows),root)
    dg,tokens = model(msg)
    require(dg == standard(msg), "Qwencoin model circuit disagrees with standard SHA-256")
    return {"version":VERSION, "network":network, "count":len(rows), "root":root.hex(),
            "anchor_payload":(TAG+dg).hex(), "model_tokens":tokens, "receipts":rows}

def prove(batch, index):
    require(batch.get("version")==VERSION, "unknown batch version")
    t,rows=tree_and_rows(batch["receipts"])
    root=t[-1][0]
    count=len(rows)
    require(type(index) is int and 0<=index<count,"index outside batch")
    dg=standard(anchor_preimage(batch["network"],count,root))
    require(batch["count"]==count and batch["root"]==root.hex() and batch["anchor_payload"]==(TAG+dg).hex(),
            "batch manifest commitments disagree")
    i=index
    path=[]
    for level in t[:-1]:
        s=i^1
        path.append((level[s] if s<len(level) else level[i]).hex())
        i//=2
    return {"version":VERSION,"network":batch["network"],"index":index,"count":count,"receipt":rows[index],"siblings":path}

def verify(proof, expected_payload):
    require(proof.get("version")==VERSION,"unknown proof version")
    count=proof["count"]
    i=proof["index"]
    require(type(count) is int and 1<=count<=MAX_LEAVES and type(i) is int and 0<=i<count,
            "invalid proof dimensions")
    payload=hx(expected_payload,36)
    require(payload[:4]==TAG,"wrong anchor payload type")
    siblings=proof["siblings"]
    require(isinstance(siblings,list) and len(siblings)==(count-1).bit_length(),"wrong path length")
    d=leaf(proof["receipt"])
    width=count
    for item in siblings:
        s=hx(item,32)
        if (i^1)>=width:
            require(s==d,"noncanonical odd-node path")
        d=parent(s,d) if i&1 else parent(d,s)
        i//=2
        width=(width+1)//2
    m=anchor_preimage(proof["network"],count,d)
    require(hashlib.sha256(m).digest()==payload[4:],"proof does not match expected anchor payload")
    return {"binding":"PASS","root":d.hex(),"anchor_payload":payload.hex(),
            "source_consensus_verified_by_this_check":False,"anchor_inclusion_verified_by_this_check":False}

class LoopbackBTC(Btc):
    def __init__(self, cli, data, port, home, chain):
        super().__init__(cli,data,port,home)
        self.argv=[str(cli),"-chain="+chain,f"-datadir={data}",f"-rpcport={port}",
                   "-rpcconnect=127.0.0.1","-rpcclienttimeout=8"]

class BoundedHolo(Holo):
    # Only frozen banks that also match the finalized local RPC block are accepted.
    # Keep the log adapter bounded. A missing/out-of-window record fails closed.
    def load_hashes(self, slots):
        import re
        self.hashes=defaultdict(set)
        with (self.ledger/"validator.log").open("rb") as file:
            file.seek(max(0,file.seek(0,os.SEEK_END)-64*1024*1024))
            if file.tell():
                file.readline()
            p=re.compile(rb"bank frozen: (\d+) hash: ([1-9A-HJ-NP-Za-km-z]+) signature_count: \d+ last_blockhash: ([1-9A-HJ-NP-Za-km-z]+)")
            for row in file:
                m=p.search(row)
                if m and int(m[1]) in slots:
                    self.hashes[int(m[1])].add((m[2].decode(),m[3].decode()))
    def at(self, slot):
        block=self.rpc("getBlock",slot,{"commitment":"finalized","transactionDetails":"none","rewards":False})
        require(isinstance(block,dict),"finalized HoloSol block unavailable")
        possible={a for a,b in self.hashes[slot] if b==block["blockhash"]}
        require(len(possible)==1,"no unique local frozen-bank witness for finalized block")
        return possible.pop(),block["blockhash"]

def verify_sources(rows, network, btc, holo, confirmations):
    require(network in NETWORK,"unsupported source network")
    require(type(confirmations) is int and confirmations >= (6 if network=="mainnet" else 3),"Bitcoin confirmation floor not met")
    info=btc.call("getblockchaininfo")
    want="main" if network=="mainnet" else "regtest"
    require(info["chain"]==want and info["initialblockdownload"] is False,"Bitcoin not ready on selected chain")
    start_height,start_tip=info["blocks"],info["bestblockhash"]
    bg,sg=btc.genesis(),holo.genesis()
    if network=="mainnet":
        require((bg,sg)==(BTC_MAIN,SOL_MAIN),"mainnet genesis mismatch")
    else:
        require(bg!=BTC_MAIN and sg!=SOL_MAIN,"mainnet genesis under regtest")
    require(holo.rpc("getHealth")=="ok","HoloSol local RPC is not healthy")
    h=holo.height()
    require(type(h) is int and h>=0,"invalid HoloSol finalized height")
    holo.load_hashes({r["sol_slot"] for r in rows})
    btc_cache={}
    sol_cache={}
    for r in rows:
        b,s=r["btc_height"],r["sol_slot"]
        require((r["btc_genesis"],r["sol_genesis"])==(bg,sg),"receipt network mismatch")
        require(1<=b<=start_height-confirmations+1 and 1<=s<=h,"source lacks confirmations or finality")
        if b not in btc_cache:
            bh=btc.blockid(b)
            header=hx(btc.header(bh),80)
            require(standard(standard(header))[::-1].hex()==bh,"Bitcoin header hash mismatch")
            btc_cache[b]=header.hex()
        if s not in sol_cache:
            sol_cache[s]=holo.at(s)
        require(btc_cache[b]==r["btc_header"],"noncanonical Bitcoin header")
        require(sol_cache[s]==(r["sol_bank"],r["sol_block"]),"noncanonical HoloSol bank or block")
    require(btc.blockid(start_height)==start_tip,"Bitcoin tip reorganized during verification")

def read_json(path,max_bytes=MAX_INPUT):
    with path.open("rb") as f:
        data=f.read(max_bytes+1)
    require(len(data)<=max_bytes,"input too large")
    def pairs(entries):
        out={}
        for k,v in entries:
            require(k not in out,"duplicate JSON key")
            out[k]=v
        return out
    return json.loads(data,object_pairs_hook=pairs)

def write_json(path,obj):
    # Never overwrite an existing receipt; atomically expose only a finished file.
    with tempfile.NamedTemporaryFile(mode="wb",prefix=".tnb-",dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write((json.dumps(obj,sort_keys=True,separators=(",",":"))+"\n").encode())
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.link(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)

def port(raw):
    n=int(raw)
    if not 1 <= n <= 65535: raise argparse.ArgumentTypeError("port outside 1..65535")
    return n

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p=parser.add_subparsers(dest="cmd",required=True)
    b=p.add_parser("build",help="require live local source evidence and qsha parity")
    b.add_argument("input",type=Path,help="JSON array of typed v1 BTC/HoloSol pair receipts")
    b.add_argument("output",type=Path)
    b.add_argument("--network",choices=tuple(NETWORK),required=True)
    b.add_argument("--btc-cli",type=Path,required=True)
    b.add_argument("--btc-datadir",type=Path,required=True)
    b.add_argument("--btc-rpc-port",type=port,required=True)
    b.add_argument("--holo-ledger",type=Path,required=True)
    b.add_argument("--holo-rpc-port",type=port,required=True)
    b.add_argument("--qsha-library",type=Path,required=True)
    b.add_argument("--bitcoin-confirmations",type=int)
    q=p.add_parser("prove",help="prove an index in canonical leaf order")
    q.add_argument("input",type=Path)
    q.add_argument("index",type=int)
    q.add_argument("output",type=Path)
    v=p.add_parser("verify",help="verify membership against an independently supplied OP_RETURN payload")
    v.add_argument("proof",type=Path)
    v.add_argument("--expected-payload",required=True)
    a=parser.parse_args(argv)
    try:
        if a.cmd=="build":
            want="main" if a.network=="mainnet" else "regtest"
            btc=LoopbackBTC(a.btc_cli.resolve(),a.btc_datadir.resolve(),a.btc_rpc_port,a.btc_datadir.resolve(),want)
            holo=BoundedHolo(a.holo_rpc_port,a.holo_ledger.resolve())
            conf=a.bitcoin_confirmations if a.bitcoin_confirmations is not None else (6 if want=="main" else 3)
            g=lambda rows,n:verify_sources(rows,n,btc,holo,conf)
            result=build(read_json(a.input),a.network,g,Model(a.qsha_library.resolve()))
            write_json(a.output,result)
            print(json.dumps({k:v for k,v in result.items() if k!="receipts"},sort_keys=True))
        elif a.cmd=="prove":
            write_json(a.output,prove(read_json(a.input),a.index))
        else:
            print(json.dumps(verify(read_json(a.proof,8192),a.expected_payload),sort_keys=True))
    except (BatchError,OSError,RuntimeError,ValueError,KeyError,TypeError,AttributeError) as exc:
        print("Triple Node batch rejected: "+str(exc),file=sys.stderr)
        return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())
