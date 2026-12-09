#!/usr/bin/env python3
"""Read-only EVM observation of a pinned chain's finalized block."""
import argparse
import http.client
import json
import re
import sys
from urllib import error, parse, request

ETH_MAINNET_GENESIS = "0xd4e56740f876aef8c010b86a40d5f56745a118d0906a34e69aec8c0db1cb8fa3"
RPC_METHODS = frozenset({"eth_chainId", "eth_getBlockByNumber"})
MAX_RESPONSE = 16 * 1024 * 1024
LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})


class ProbeError(RuntimeError):
    """Error whose text can be safely shown without leaking endpoints or keys."""


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def endpoint(value, *, local_only=False):
    try:
        parts = parse.urlsplit(value)
        parsed_port = parts.port
        local = parts.hostname in LOOPBACK
        if (not parts.hostname or parsed_port == 0 or parts.username is not None
                or parts.password is not None or "#" in value
                or any(c.isspace() or ord(c) < 33 for c in value)
                or parts.scheme != "https" and not (local and parts.scheme == "http")
                or local_only and (not local or parts.path not in ("", "/") or parts.query)):
            raise ValueError
        return parts, local
    except ValueError:
        description = "a literal loopback or localhost origin" if local_only else "HTTPS or a loopback HTTP URL"
        raise ProbeError(f"endpoint must be {description} with no URL userinfo or fragment") from None


def hash32(value, name):
    if not isinstance(value, str) or not re.fullmatch(r"0x[0-9a-fA-F]{64}", value, re.ASCII):
        raise ProbeError(f"invalid {name}: expected a 32-byte hex value")
    return value.lower()


def quantity(value, name):
    if not isinstance(value, str) or not re.fullmatch(r"0x(?:0|[1-9a-fA-F][0-9a-fA-F]{0,63})", value, re.ASCII):
        raise ProbeError(f"invalid {name}: expected a canonical hex quantity")
    return int(value, 16)


def opener_for(local):
    # In particular, don't accidentally send loopback requests through env proxies.
    return request.build_opener(*([request.ProxyHandler({})] if local else []), NoRedirect())


def json_response(opener, req, operation):
    try:
        with opener.open(req, timeout=10) as resp:
            raw = resp.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ProbeError(f"{operation}: response exceeded limit")
        return json.loads(raw)
    except error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code == 402:
            raise ProbeError(f"{operation}: payment required; no payment attempted") from None
        raise ProbeError(f"{operation}: HTTP {code}") from None
    except (OSError, ValueError, http.client.HTTPException):
        raise ProbeError(f"{operation}: transport failure or invalid JSON") from None


class EvmRPC:
    def __init__(self, url):
        _, self.local = endpoint(url)
        self.url = url
        self.opener = opener_for(self.local)
        self.counter = 0

    def call(self, method, params):
        if method not in RPC_METHODS:
            raise ProbeError("RPC method not permitted")
        self.counter += 1
        req = request.Request(
            self.url, method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            data=json.dumps({"jsonrpc": "2.0", "id": self.counter,
                             "method": method, "params": params}, separators=(",", ":")).encode(),
        )
        result = json_response(self.opener, req, method)
        if (not isinstance(result, dict) or result.get("jsonrpc") != "2.0"
                or type(result.get("id")) is not int or result["id"] != self.counter
                or result.get("error") is not None or "result" not in result):
            raise ProbeError(f"{method}: unsuccessful or malformed RPC reply")
        return result["result"]


class LocalBeacon:
    def __init__(self, url):
        parts, _ = endpoint(url, local_only=True)
        self.url = parse.urlunsplit((parts.scheme, parts.netloc, "/eth/v2/beacon/blocks/finalized", "", ""))
        self.opener = opener_for(True)

    def finalized_execution(self):
        req = request.Request(self.url, method="GET", headers={"Accept": "application/json"})
        result = json_response(self.opener, req, "Beacon finalized block")
        if (not isinstance(result, dict) or result.get("finalized") is not True
                or result.get("execution_optimistic") is not False):
            raise ProbeError("Beacon RPC did not report finalized, execution-validated data")
        try:
            payload = result["data"]["message"]["body"]["execution_payload"]
            height = payload["block_number"]
            if not isinstance(height, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,19})", height, re.ASCII):
                raise ProbeError("invalid Beacon execution block number")
            return int(height), hash32(payload["block_hash"], "Beacon block hash"), hash32(payload["state_root"], "Beacon state root")
        except (KeyError, TypeError):
            raise ProbeError("Beacon finalized block has no execution payload") from None


def block_tuple(block, label):
    if not isinstance(block, dict):
        raise ProbeError(f"{label} block is unavailable")
    return (quantity(block.get("number"), f"{label} height"),
            hash32(block.get("hash"), f"{label} block hash"),
            hash32(block.get("stateRoot"), f"{label} state root"))


def observe(rpc, chain_id, expected_genesis, beacon=None):
    """Return only the observation; never call a wallet or mutate a chain."""
    expected_genesis = hash32(expected_genesis, "genesis pin")
    if type(chain_id) is not int or not 0 < chain_id < 2**256:
        raise ProbeError("expected chain ID is outside uint256")
    if beacon is not None and (chain_id != 1 or expected_genesis != ETH_MAINNET_GENESIS or not rpc.local):
        raise ProbeError("Beacon cross-check requires local Ethereum mainnet execution RPC and its exact genesis pin")
    if quantity(rpc.call("eth_chainId", []), "chain ID") != chain_id:
        raise ProbeError("RPC chain ID did not match the requested chain")
    genesis = rpc.call("eth_getBlockByNumber", ["0x0", False])
    if (not isinstance(genesis, dict) or quantity(genesis.get("number"), "genesis height") != 0
            or hash32(genesis.get("hash"), "genesis block hash") != expected_genesis):
        raise ProbeError("RPC genesis block did not match the pinned hash")
    # No fallback to latest, safe, block zero, or any other finality tag.
    finalized = block_tuple(rpc.call("eth_getBlockByNumber", ["finalized", False]), "finalized")
    height, digest, state_root = finalized
    if height == 0:
        raise ProbeError("RPC has not reported a finalized post-genesis block")
    canonical = block_tuple(rpc.call("eth_getBlockByNumber", [hex(height), False]), "canonical")
    if canonical != finalized:
        raise ProbeError("finalized and canonical-height RPC replies disagree")
    if beacon is not None and beacon.finalized_execution() != finalized:
        raise ProbeError("local execution and Beacon finalized data disagree; rerun after both clients catch up")
    return {
        "mode": "evm-rpc-observation",
        "chain_id": chain_id,
        "genesis_hash": expected_genesis,
        "finality_tag": "finalized",
        "height": height,
        "blockhash": digest,
        "state_root": state_root,
        "canonical_height_match": True,
        "trust_scope": ("operator_local_ethereum_mainnet_el_cl"
                        if beacon is not None else "rpc_provider_observation"),
        "local_beacon_execution_payload_match": (True if beacon is not None else None),
        "independent_consensus_verification": False,
        "l2_finality_verified": False,
        "anchored": False,
    }


def chain_id_arg(value):
    base = 16 if value.startswith("0x") else 10
    try:
        if base == 16:
            result = quantity(value, "chain ID")
        elif re.fullmatch(r"[1-9][0-9]{0,77}", value, re.ASCII):
            result = int(value)
        else:
            raise ValueError
        if not 0 < result < 2**256:
            raise ValueError
        return result
    except (ValueError, ProbeError):
        raise argparse.ArgumentTypeError("chain ID must be a positive integer less than 2**256") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--rpc-url", required=True, help="explicit HTTPS or loopback HTTP execution RPC")
    parser.add_argument("--chain-id", required=True, type=chain_id_arg, help="expected chain ID (decimal or 0x hex)")
    parser.add_argument("--genesis-hash", required=True, help="expected genesis block hash (0x followed by 64 hex digits)")
    parser.add_argument("--beacon-url", help="optional loopback Beacon origin for Ethereum Mainnet only")
    args = parser.parse_args(argv)
    try:
        result = observe(EvmRPC(args.rpc_url), args.chain_id, args.genesis_hash,
                         LocalBeacon(args.beacon_url) if args.beacon_url is not None else None)
    except ProbeError as exc:
        print(f"Triple Node: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
