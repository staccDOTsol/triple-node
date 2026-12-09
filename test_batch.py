import copy
import json
import pathlib
import struct
import tempfile
import time
import unittest
from batch import (BatchError, MAX_LEAVES, anchor_preimage, build, leaf, prove, standard,
                   tree_and_rows, verify, verify_sources, write_json, read_json)
from receipt import Model

ZERO = "1" * 32

def fixture(i):
    h=struct.pack("<I", i)+b"\0"*76
    return {"lab":f"{i:064x}","btc_genesis":"a"*64,"btc_height":1,"btc_header":h.hex(),
            "sol_genesis":ZERO,"sol_slot":1,"sol_bank":ZERO,"sol_block":ZERO}

def model(raw):
    return standard(raw),1

class BatchTests(unittest.TestCase):
    def build(self, rows):
        return build(rows,"regtest",lambda *a:None,model)

    def test_odd_and_large_trees(self):
        for n in (1,2,3,7,4096,4097):
            b=self.build([fixture(i) for i in range(n)])
            for i in {0,n//2,n-1}:
                p=prove(b,i)
                self.assertEqual(verify(p,b["anchor_payload"])["binding"],"PASS")

    def test_reproducible(self):
        rows=[fixture(i) for i in range(17)]
        self.assertEqual(self.build(rows),self.build(rows[::-1]))

    def test_duplicate_and_limit(self):
        with self.assertRaises(BatchError):self.build([fixture(0),fixture(0)])
        with self.assertRaises(BatchError):tree_and_rows([{}]*(MAX_LEAVES+1))

    def test_negative_controls(self):
        b=self.build([fixture(i) for i in range(3)])
        p=prove(b,2)
        for field,val in (("index",1),("network","mainnet"),("count",4),("siblings",p["siblings"]+[p["siblings"][0]])):
            q=copy.deepcopy(p);q[field]=val
            with self.assertRaises(BatchError):verify(q,b["anchor_payload"])
        q=copy.deepcopy(p);q["receipt"]["sol_slot"]=2
        with self.assertRaises(BatchError):verify(q,b["anchor_payload"])
        with self.assertRaises(BatchError):verify(p,"00"*36)
        b["root"]="00"*32
        with self.assertRaises(BatchError):prove(b,2)

    def test_gate_and_model_fail_closed(self):
        def refuse(*a):raise BatchError("noncanonical")
        with self.assertRaisesRegex(BatchError,"noncanonical"):
            build([fixture(0)],"regtest",refuse,model)
        with self.assertRaisesRegex(BatchError,"disagrees"):
            build([fixture(0)],"regtest",lambda *a:None,lambda p:(b"\0"*32,1))

    def test_real_qsha(self):
        so=pathlib.Path("bin/qwc/exec/libqsha.so")
        if not so.exists():
            self.skipTest("optional released Qwencoin executor not installed")
        obj=build([fixture(i) for i in range(9)],"regtest",lambda *a:None,Model(so.resolve()))
        self.assertGreater(obj["model_tokens"],100)
        self.assertEqual(obj["anchor_payload"],self.build([fixture(i) for i in range(9)])["anchor_payload"])

    def test_local_source_gate(self):
        r=fixture(0)
        class BTC:
            reorg=False
            def call(self,*a): return {"chain":"regtest","initialblockdownload":False,"blocks":3,"bestblockhash":"tip"}
            def genesis(self): return r["btc_genesis"]
            def blockid(self,h):
                if h==3: return "fork" if self.reorg else "tip"
                return standard(standard(bytes.fromhex(r["btc_header"])))[::-1].hex()
            def header(self,h): return r["btc_header"]
        class Holo:
            witnesses=0
            def genesis(self):return r["sol_genesis"]
            def rpc(self,name):return "ok"
            def height(self):return 1
            def load_hashes(self,slots):self.witnesses+=1
            def at(self,slot):return (r["sol_bank"],r["sol_block"])
        b,h=BTC(),Holo()
        verify_sources([r],"regtest",b,h,3)
        self.assertEqual(h.witnesses,1)
        b.reorg=True
        with self.assertRaisesRegex(BatchError,"reorganized"):verify_sources([r],"regtest",b,h,3)
        with self.assertRaises(BatchError):verify_sources([r],"mainnet",b,h,6)
        with self.assertRaises(BatchError):verify_sources([r],"regtest",b,h,1)

    def test_atomic_and_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/"out.json"
            write_json(p,{"a":1})
            with self.assertRaises(FileExistsError):write_json(p,{"a":2})
            self.assertEqual(read_json(p),{"a":1})
            p.write_text('{"a":0,"a":1}')
            with self.assertRaises(BatchError):read_json(p)

if __name__=="__main__":
    unittest.main()
