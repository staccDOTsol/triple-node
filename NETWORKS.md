# Networks

The default Triple Node lab is isolated: Bitcoin Core and Qwencoin regtest,
plus a fresh local HoloSol ledger. Only the local lab makes a Qwencoin anchor,
using throwaway regtest funds. It is not BIP 325 Signet or a mainnet test.

Devnet, Testnet, and Mainnet Beta are explicit **read-only Solana RPC observations**:

```sh
python3 live_probe.py --devnet
python3 live_probe.py --network testnet
python3 live_probe.py --mainnet
python3 live_probe.py --testnet --slot YOUR_FINALIZED_SLOT
```

The probe uses Solana's [official public RPC endpoints](https://solana.com/developers/docs/references/clusters)
and [full genesis pins](https://github.com/solana-labs/solana/blob/master/sdk/src/genesis_config.rs).
An optional `--rpc-url https://...` selects a different provider for the same
cluster. The probe refuses redirects and exits on a genesis mismatch. No
network fallback exists. Mainnet Beta must be explicitly chosen with
--mainnet or --network mainnet. It requests only genesis, slot, and block
metadata. There are no wallet, faucet, signing, transaction, or anchor calls.
Bitcoin and Qwencoin are not contacted on these paths.

The RPC reports the Solana **blockhash**, which is distinct from the HoloSol
frozen-bank hash. Standard RPC does not expose the latter, so the probe reports
`bank_hash: null` and does not emit Triple Node receipts. The selected RPC's
`finalized` commitment is a provider claim, not independent Solana consensus
verification. Genesis pins prevent accidental cluster mismatches; they do not
protect against a dishonest provider. Rate limits, unavailable blocks, or a
mismatched genesis cause an error. If no slot is selected, the probe uses the
most recent available block in a small finalized window.
