import contextlib
import io
import unittest
from unittest.mock import patch

import live_probe as p

BLOCK = {"blockhash": "11111111111111111111111111111112", "parentSlot": 98}


class FakeRPC:
    def __init__(self, network, **responses):
        self.calls = []
        self.responses = dict(getGenesisHash=p.CLUSTERS[network][1], getSlot=100,
                              getBlocks=[98, 99], getBlock=BLOCK)
        self.responses.update(responses)

    def call(self, method, params):
        self.calls.append((method, params))
        return self.responses[method]


class TestProbe(unittest.TestCase):
    def test_all_networks_and_hash_boundary(self):
        for network in p.CLUSTERS:
            with self.subTest(network=network):
                rpc = FakeRPC(network)
                obs = p.observe(network, rpc)
                self.assertEqual(obs["network"], network)
                self.assertEqual(obs["slot"], 99)  # finalized head could be skipped
                self.assertEqual(obs["blockhash"], BLOCK["blockhash"])
                self.assertIsNone(obs["bank_hash"])
                self.assertFalse(obs["independent_consensus_verification"])
                self.assertFalse(obs["anchored"])
                self.assertEqual([x[0] for x in rpc.calls],
                                 ["getGenesisHash", "getSlot", "getBlocks", "getBlock"])
                self.assertEqual(rpc.calls[-1][1][1]["commitment"], "finalized")

    def test_wrong_network_exits_before_slot_or_block_reads(self):
        rpc = FakeRPC("mainnet")
        with self.assertRaisesRegex(p.ProbeError, "does not match"):
            p.observe("devnet", rpc)
        self.assertEqual(rpc.calls, [("getGenesisHash", [])])

    def test_explicit_slot_not_finalized(self):
        rpc = FakeRPC("devnet")
        with self.assertRaisesRegex(p.ProbeError, "not finalized"):
            p.observe("devnet", rpc, 101)
        self.assertEqual([x[0] for x in rpc.calls], ["getGenesisHash", "getSlot"])

    def test_bad_rpcs_fail_closed(self):
        for responses in [dict(getSlot=True), dict(getBlocks=[101]), dict(getBlocks=[]),
                          dict(getBlock=None), dict(getBlock={**BLOCK, "blockhash": "fake"}),
                          dict(getBlock={**BLOCK, "parentSlot": 110})]:
            with self.subTest(responses=responses), self.assertRaises(p.ProbeError):
                p.observe("devnet", FakeRPC("devnet", **responses))

    def test_rpc_transport_blocks_write_and_redirect(self):
        rpc = p.ReadOnlyRPC("https://api.devnet.solana.com")
        with patch.object(rpc.opener, "open") as open_request:
            with self.assertRaisesRegex(p.ProbeError, "not allowed"):
                rpc.call("sendTransaction", [])
            open_request.assert_not_called()
        self.assertIsNone(p.NoRedirect().redirect_request(None, None, 301, "", None, "https://other"))

    def test_cli_requires_network_and_rejects_unknown_network(self):
        for args in [[], ["--network", "unknown"], ["--devnet", "--testnet"], ["--testnet", "--mainnet"]]:
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as err:
                p.main(args)
            self.assertEqual(err.exception.code, 2)

    def test_cli_uses_alias_and_resolves_official_url(self):
        with patch.object(p, "ReadOnlyRPC", return_value=FakeRPC("testnet")) as rpc:
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(p.main(["--testnet", "--slot", "99"]), 0)
            rpc.assert_called_once_with(p.CLUSTERS["testnet"][0])
            self.assertIn('"network": "testnet"', stdout.getvalue())

    def test_mainnet_explicit_modes_pin_beta_url(self):
        for args in [["--mainnet"], ["--network", "mainnet"]]:
            with self.subTest(args=args), patch.object(p, "ReadOnlyRPC", return_value=FakeRPC("mainnet")) as rpc:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(p.main(args), 0)
                rpc.assert_called_once_with("https://api.mainnet-beta.solana.com")

    def test_endpoint_restrictions(self):
        for value in ["http://api.devnet.solana.com", "https://user:pass@solana.com",
                      "https://api.devnet.solana.com:8080", "https://test #frag"]:
            with self.subTest(value=value), self.assertRaises(p.ProbeError):
                p.ReadOnlyRPC(value)


if __name__ == "__main__":
    unittest.main()
