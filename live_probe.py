#!/usr/bin/env python3
"""Read-only, cluster-pinned Solana block observation."""
import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

# https://solana.com/developers/docs/references/clusters
# https://github.com/solana-labs/solana/blob/master/sdk/src/genesis_config.rs
CLUSTERS = {
    "mainnet": ("https://api.mainnet-beta.solana.com", "5eykt4UsFv8P8NJdTREpY1vzqKqZKvdpKuc147dw2N9d"),
    "devnet": ("https://api.devnet.solana.com", "EtWTRABZaYq6iMfeYKouRu166VU2xqa1wcaWoxPkrZBG"),
    "testnet": ("https://api.testnet.solana.com", "4uhcVJyU9pJkvQyS88uRDiswHXSCkY3zQawwpjk2NsNY"),
}
METHODS = frozenset({"getGenesisHash", "getSlot", "getBlocks", "getBlock"})
COMMITMENT = {"commitment": "finalized"}
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class ProbeError(Exception):
    """A safe-to-display observation failure."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def blockhash32(value):
    if not isinstance(value, str) or not 32 <= len(value) <= 44:
        raise ProbeError("RPC returned an invalid blockhash")
    number = 0
    for char in value:
        digit = B58.find(char)
        if digit < 0:
            raise ProbeError("RPC returned an invalid blockhash")
        number = number * 58 + digit
    if len(value) - len(value.lstrip("1")) + (number.bit_length() + 7) // 8 != 32:
        raise ProbeError("RPC returned an invalid blockhash")
    return value


def valid_slot(slot):
    return type(slot) is int and 0 <= slot < 2**64


class ReadOnlyRPC:
    def __init__(self, endpoint):
        try:
            url = urllib.parse.urlsplit(endpoint)
            if (url.scheme != "https" or not url.hostname or url.username is not None
                    or url.password is not None or url.fragment or url.port not in (None, 443)
                    or any(ch.isspace() or ord(ch) < 32 for ch in endpoint)):
                raise ValueError
        except ValueError:
            raise ProbeError("RPC must be an HTTPS URL on port 443 without URL userinfo or fragment") from None
        self.endpoint = endpoint
        self.opener = urllib.request.build_opener(NoRedirect())
        self.request_id = 0

    def call(self, method, params):
        if method not in METHODS:
            raise ProbeError("RPC method not allowed")
        self.request_id += 1
        request = urllib.request.Request(
            self.endpoint, data=json.dumps({"jsonrpc": "2.0", "id": self.request_id,
                                            "method": method, "params": params}).encode(),
            headers={"Content-Type": "application/json", "Accept": "application/json"}, method="POST",
        )
        try:
            with self.opener.open(request, timeout=8) as response:
                body = response.read(65_537)
            if len(body) > 65_536:
                raise ProbeError(f"{method}: response too large")
            payload = json.loads(body)
        except urllib.error.HTTPError as error:
            status = error.code
            error.close()
            raise ProbeError(f"{method}: RPC HTTP {status}") from None
        except (OSError, ValueError):
            raise ProbeError(f"{method}: RPC unavailable or invalid response") from None
        if (not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0"
                or payload.get("id") != self.request_id or "result" not in payload
                or payload.get("error") is not None):
            raise ProbeError(f"{method}: invalid or unsuccessful JSON-RPC result")
        return payload["result"]


def observe(network, rpc, requested_slot=None):
    expected = CLUSTERS[network][1]
    if rpc.call("getGenesisHash", []) != expected:
        raise ProbeError(f"{network}: RPC genesis does not match the pinned cluster")
    head = rpc.call("getSlot", [COMMITMENT])
    if not valid_slot(head):
        raise ProbeError("RPC returned an invalid finalized slot")
    if requested_slot is None:
        start = max(0, head - 63)
        recent = rpc.call("getBlocks", [start, head, COMMITMENT])
        if not isinstance(recent, list) or not 1 <= len(recent) <= 64 or any(
            not valid_slot(x) or not start <= x <= head for x in recent
        ):
            raise ProbeError("no valid block listing in the recent finalized slot window")
        slot = max(recent)
    else:
        if not valid_slot(requested_slot) or requested_slot > head:
            raise ProbeError("requested slot is not finalized on this RPC")
        slot = requested_slot
    block = rpc.call("getBlock", [slot, {**COMMITMENT, "transactionDetails": "none", "rewards": False}])
    if not isinstance(block, dict):
        raise ProbeError("finalized block unavailable (skipped or not retained)")
    parent_slot = block.get("parentSlot")
    if not valid_slot(parent_slot) or (slot > 0 and parent_slot >= slot):
        raise ProbeError("RPC returned an invalid parent slot")
    return {
        "mode": "solana-rpc-observation", "network": network, "genesis_hash": expected,
        "commitment": "finalized", "finalized_head_slot": head, "slot": slot,
        "parent_slot": parent_slot, "blockhash": blockhash32(block.get("blockhash")),
        "bank_hash": None, "bank_hash_status": "not provided by standard Solana RPC",
        "independent_consensus_verification": False, "anchored": False,
    }


def slot_arg(raw):
    try:
        value = int(raw, 10)
    except ValueError:
        value = -1
    if not valid_slot(value):
        raise argparse.ArgumentTypeError("slot must be an unsigned 64-bit integer")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--network", choices=tuple(CLUSTERS))
    mode.add_argument("--mainnet", dest="network", action="store_const", const="mainnet")
    mode.add_argument("--devnet", dest="network", action="store_const", const="devnet")
    mode.add_argument("--testnet", dest="network", action="store_const", const="testnet")
    parser.add_argument("--rpc-url", help="optional HTTPS endpoint; reported genesis must match")
    parser.add_argument("--slot", type=slot_arg, help="query this finalized slot instead of a recent one")
    args = parser.parse_args(argv)
    try:
        rpc = ReadOnlyRPC(args.rpc_url or CLUSTERS[args.network][0])
        print(json.dumps(observe(args.network, rpc, args.slot), indent=2))
    except ProbeError as error:
        print(f"Triple Node: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
