import contextlib
import io
import json
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import evm_probe as p

BASE_GENESIS_EXAMPLE = "0x" + "11" * 32  # synthetic, not a published Base genesis
HASH = "0x" + "22" * 32
ROOT = "0x" + "33" * 32
BLOCK = {"number": "0x15", "hash": HASH, "stateRoot": ROOT}


class FakeRPC:
    def __init__(self, chain_id=8453, genesis=BASE_GENESIS_EXAMPLE, local=True):
        self.calls = []
        self.local = local
        self.replies = {
            "eth_chainId": hex(chain_id),
            "0x0": {"number": "0x0", "hash": genesis},
            "finalized": BLOCK,
            "0x15": dict(BLOCK),
        }

    def call(self, method, params):
        self.calls.append((method, params))
        return self.replies[method if method == "eth_chainId" else params[0]]


class Observation(unittest.TestCase):
    def test_explicit_genesis_finalized_and_canonical(self):
        rpc = FakeRPC()
        result = p.observe(rpc, 8453, BASE_GENESIS_EXAMPLE)
        self.assertEqual(rpc.calls, [
            ("eth_chainId", []),
            ("eth_getBlockByNumber", ["0x0", False]),
            ("eth_getBlockByNumber", ["finalized", False]),
            ("eth_getBlockByNumber", ["0x15", False]),
        ])
        self.assertEqual((result["height"], result["blockhash"], result["state_root"]), (21, HASH, ROOT))
        self.assertEqual(result["trust_scope"], "rpc_provider_observation")
        self.assertFalse(result["independent_consensus_verification"])
        self.assertFalse(result["l2_finality_verified"])
        self.assertFalse(result["anchored"])

    def test_chain_mismatch_stops_before_genesis(self):
        rpc = FakeRPC(chain_id=10)
        with self.assertRaisesRegex(p.ProbeError, "chain ID did not match"):
            p.observe(rpc, 8453, BASE_GENESIS_EXAMPLE)
        self.assertEqual(rpc.calls, [("eth_chainId", [])])

    def test_genesis_mismatch_stops_before_finalized(self):
        rpc = FakeRPC()
        with self.assertRaisesRegex(p.ProbeError, "genesis block did not match"):
            p.observe(rpc, 8453, HASH)
        self.assertEqual(len(rpc.calls), 2)

    def test_unavailable_finalized_never_falls_back(self):
        rpc = FakeRPC()
        rpc.replies["finalized"] = None
        with self.assertRaisesRegex(p.ProbeError, "finalized block is unavailable"):
            p.observe(rpc, 8453, BASE_GENESIS_EXAMPLE)
        self.assertEqual(rpc.calls[-1][1], ["finalized", False])

    def test_rejects_bad_hashes_zero_height_or_wrong_number(self):
        for block in [dict(BLOCK, hash="bad"), dict(BLOCK, stateRoot=None),
                      dict(BLOCK, number="0x00"), dict(BLOCK, number="0x0"),
                      dict(BLOCK, number=21)]:
            with self.subTest(block=block), self.assertRaises(p.ProbeError):
                rpc = FakeRPC()
                rpc.replies["finalized"] = block
                p.observe(rpc, 8453, BASE_GENESIS_EXAMPLE)

    def test_same_height_fork_and_state_root_mismatches(self):
        for change in [dict(hash="0x" + "44" * 32), dict(stateRoot="0x" + "44" * 32)]:
            with self.subTest(change=change), self.assertRaisesRegex(p.ProbeError, "canonical-height"):
                rpc = FakeRPC()
                rpc.replies["0x15"].update(change)
                p.observe(rpc, 8453, BASE_GENESIS_EXAMPLE)

    def test_beacon_only_for_trusted_mainnet_loopback_policy(self):
        for chain, genesis, local in [
            (8453, BASE_GENESIS_EXAMPLE, True),
            (1, BASE_GENESIS_EXAMPLE, True),
            (1, p.ETH_MAINNET_GENESIS, False),
        ]:
            with self.subTest(chain=chain, genesis=genesis, local=local), self.assertRaises(p.ProbeError):
                rpc = FakeRPC(chain_id=chain, genesis=genesis, local=local)
                p.observe(rpc, chain, genesis, Mock())
            self.assertEqual(rpc.calls, [])

    def test_beacon_payload_matches_but_is_not_independent_consensus_verification(self):
        rpc = FakeRPC(chain_id=1, genesis=p.ETH_MAINNET_GENESIS)
        beacon = Mock()
        beacon.finalized_execution.return_value = (21, HASH, ROOT)
        result = p.observe(rpc, 1, p.ETH_MAINNET_GENESIS, beacon)
        self.assertTrue(result["local_beacon_execution_payload_match"])
        self.assertEqual(result["trust_scope"], "operator_local_ethereum_mainnet_el_cl")
        self.assertFalse(result["independent_consensus_verification"])
        beacon.finalized_execution.return_value = (20, HASH, ROOT)
        with self.assertRaisesRegex(p.ProbeError, "execution and Beacon"):
            p.observe(rpc, 1, p.ETH_MAINNET_GENESIS, beacon)

    def test_beacon_refuses_optimistic_or_unfinalized(self):
        beacon = p.LocalBeacon("http://127.0.0.1:5052")
        for data in [{"finalized": True, "execution_optimistic": True},
                     {"finalized": False, "execution_optimistic": False},
                     {"finalized": 1, "execution_optimistic": False}]:
            with self.subTest(data=data), patch.object(p, "json_response", return_value=data):
                with self.assertRaisesRegex(p.ProbeError, "did not report finalized"):
                    beacon.finalized_execution()

    def test_beacon_returns_execution_not_beacon_root(self):
        beacon = p.LocalBeacon("http://127.0.0.1:5052")
        data = {"finalized": True, "execution_optimistic": False, "data": {"message": {
            "state_root": BASE_GENESIS_EXAMPLE,
            "body": {"execution_payload": dict(block_number="21", block_hash=HASH, state_root=ROOT)},
        }}}
        with patch.object(p, "json_response", return_value=data) as send:
            self.assertEqual(beacon.finalized_execution(), (21, HASH, ROOT))
            req = send.call_args.args[1]
            self.assertEqual(req.get_method(), "GET")
            self.assertTrue(req.full_url.endswith("/eth/v2/beacon/blocks/finalized"))


class Transport(unittest.TestCase):
    def test_no_write_rpc(self):
        rpc = p.EvmRPC("http://127.0.0.1:8545")
        with patch.object(p, "json_response") as send:
            with self.assertRaisesRegex(p.ProbeError, "not permitted"):
                rpc.call("eth_sendRawTransaction", [])
            send.assert_not_called()

    def test_url_and_redirect_policy(self):
        for url in ["http://example.com", "https://user:secret@host", "https://host#"]:
            with self.subTest(url=url), self.assertRaises(p.ProbeError):
                p.EvmRPC(url)
        with self.assertRaises(p.ProbeError):
            p.LocalBeacon("https://example.com")
        self.assertIsNone(p.NoRedirect().redirect_request(None, None, 302, "", None, "https://other"))

    def test_402_exits_without_payment_and_redacts_url(self):
        opener = Mock()
        url = "https://example.com/private?key=SECRET"
        opener.open.side_effect = HTTPError(url, 402, "payment", {}, io.BytesIO(b"payment details"))
        with self.assertRaises(p.ProbeError) as raised:
            p.json_response(opener, p.request.Request(url), "eth_chainId")
        self.assertIn("no payment attempted", str(raised.exception))
        self.assertNotIn("SECRET", str(raised.exception))
        opener.open.assert_called_once()

    def test_cli_requires_explicit_chain_and_pin(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            p.main(["--rpc-url", "http://127.0.0.1:8545"])
        self.assertEqual(raised.exception.code, 2)

    def test_cli_with_explicit_read_only_args(self):
        rpc = FakeRPC()
        out = io.StringIO()
        with patch.object(p, "EvmRPC", return_value=rpc), contextlib.redirect_stdout(out):
            self.assertEqual(p.main(["--rpc-url", "https://rpc.example", "--chain-id", "0x2105",
                                     "--genesis-hash", BASE_GENESIS_EXAMPLE]), 0)
        self.assertEqual(json.loads(out.getvalue())["chain_id"], 8453)


if __name__ == "__main__":
    unittest.main()
