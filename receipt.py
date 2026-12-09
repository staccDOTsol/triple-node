"""Triple Node v1. Digest binding, source validation, and anchor inclusion are separate."""
import ctypes as C
import hashlib
import re
import struct

DOMAIN=b"TripleNode/receipt/v1\x00"
ANCHOR=b"TNR1"
B58="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

def b58_32(s):
    n=0
    for c in s:
        n=n*58+B58.index(c)
    b=b"\0"*(len(s)-len(s.lstrip("1")))+n.to_bytes((n.bit_length()+7)//8,"big")
    if len(b)!=32:
        raise ValueError("expected 32-byte base58")
    return b

def hx(s, n):
    if not isinstance(s,str) or not re.fullmatch("[0-9a-f]{%d}"%(2*n),s):
        raise ValueError(f"expected {n} canonical hex bytes")
    return bytes.fromhex(s)

def encode(x):
    if set(x)!={"lab","btc_genesis","btc_height","btc_header","sol_genesis","sol_slot","sol_bank","sol_block"}:
        raise ValueError("unknown/missing fields")
    for k in ("btc_height","sol_slot"):
        if type(x[k]) is not int or not 0<=x[k]<2**64: raise ValueError(k)
    return (DOMAIN+hx(x["lab"],32)+hx(x["btc_genesis"],32)+struct.pack(">Q",x["btc_height"])
            +hx(x["btc_header"],80)+b58_32(x["sol_genesis"])+struct.pack(">Q",x["sol_slot"])
            +b58_32(x["sol_bank"])+b58_32(x["sol_block"]))

def standard(raw): return hashlib.sha256(raw).digest()

class Model:
    def __init__(self,path):
        self.fn=C.CDLL(str(path)).qsha_sha256
        self.fn.argtypes=[C.c_void_p,C.c_size_t,C.c_void_p]
        self.fn.restype=C.c_long
    def __call__(self,raw):
        buf=C.create_string_buffer(32)
        tokens=self.fn(C.create_string_buffer(raw),len(raw),buf)
        if tokens<=0: raise RuntimeError("qsha executor did not run")
        return buf.raw,tokens

def binding(receipt,digest,model):
    raw=encode(receipt)
    m,tokens=model(raw)
    if m!=standard(raw): raise RuntimeError("circuit parity failure")
    return m==digest,tokens

def source(receipt,btc,holo):
    """Independent current-node checks. No self-certified RPC endpoints in receipt."""
    encode(receipt)
    if btc.genesis()!=receipt["btc_genesis"] or holo.genesis()!=receipt["sol_genesis"]:
        return False
    if btc.height()<receipt["btc_height"]+2:
        return False
    blockid=btc.blockid(receipt["btc_height"])
    header=hx(receipt["btc_header"],80)
    if standard(standard(header))[::-1].hex()!=blockid or btc.header(blockid)!=header.hex():
        return False
    sol=holo.lookup(receipt["sol_slot"])
    return sol==(receipt["sol_bank"],receipt["sol_block"])
