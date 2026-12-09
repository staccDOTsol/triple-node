# hApp receipts: post-quantum attribution and two independent checkpoints

This is an app-layer prototype, not a Holochain conductor deployment or a chain upgrade. The existing Triple Node batch CLI remains reserved for Bitcoin/HoloSol source observations. Application entries use the separate **HAP1** format and are signed claims, not assertions of source-chain consensus.

## Run this kit

Use Node.js 24.6+ with ML-DSA support (tested on Node 24.22.3) and Python 3 for the optional regtest harness. Never reuse a production wallet or private key in the demo. Only synthetic entries and public verification artifacts are included.

```sh
cd happ
node happ.mjs --help
node happ_key_binding_demo.mjs binding-example.json
node happ.mjs verify receipts/proof-0.json receipts/entry-0.txt receipts/public.pem 484150314bb76acbd2e9f9235fed8119c86e1c7fbb33f4a80db13366d5159ee420997c1d
```

See [regtest results](receipts/results.json) for the mapping from proof index to entry filename and the two transaction inclusion proofs. The CLI's `verify` checks signature and membership against a supplied, independently obtained payload. It does not blindly trust a manifest as a checkpoint or imply chain inclusion.

To reproduce the chain test from the repository root, initialize the [Triple Node lab](../README.md) with audited Linux node binaries under the existing `bin/btc` and `bin/qwc` layout, then run: `python3 happ/happ_regtest.py --work /tmp/happ-fresh-run`. It refuses a pre-existing run directory, starts only fresh loopback regtest nodes, requires both nodes at height zero, generates test funds and shuts down those processes on exit. It never runs HoloSol or uses live wallets.

## Mainnet checkpoint

The same synthetic 36-byte HAP1 checkpoint was published separately from the block-102 regtest demo. The anchors record the commitment, not the underlying entries or the truth of their claims.

| Network | Verified result | Fee |
| --- | --- | --- |
| Solana mainnet | [Finalized Memo v2 transaction](https://explorer.solana.com/tx/2tS3kRNdYGKRLUy2xwHseo4jp4yAKTUgPoDS1EG2Wakp4Lf6m7fMk5BkG7aE4PABj5krMNiYQFjy5ZZbXcq8Z7cK), slot **479,272,200**. One memo, no transfer. | 5,000 lamports |
| Qwencoin mainnet | [Transaction inclusion evidence](https://staccs-triple-node.static.hf.space/happ/receipts/qwencoin-mainnet-inclusion.json), block **17,728**. | 477 atoms |
| Arbitrum One | [Successful zero-value transaction](https://arbiscan.io/tx/0x4ef7585df75bcc6fb1d28fc6641b545889adea15f28af896da7848faecc05710), block **531,629,016**. Exact 36-byte calldata and a successful block receipt verified. RPC-finalized when observed at finalized head **531,631,508** (not an independent Ethereum L1 settlement proof). | 434,083,404,000 wei |
| Bitcoin mainnet via OpenTimestamps | [Completed timestamp](receipts/checkpoint-mainnet.bin.ots) for the [exact checkpoint](receipts/checkpoint-mainnet.bin), verified against two public Bitcoin block sources at [block **979,368**](https://mempool.space/block/00000000000000000000b4636d131bc352efc67a0c43d9661af47666a09b86fd). [Header and proof hashes](receipts/bitcoin-mainnet-inclusion.json). | Calendar anchor; no wallet spend for this proof. |
| Bitcoin mainnet direct | [Broadcast OP_RETURN checkpoint](https://mempool.space/tx/78ecaf3c986809115a17c1bd3e440de80ff53bb72b317dc05beaa7f8ea2cb544). Confirmed at **979,376**. The exact 36 bytes were verified and the Merkle branch was recomputed against the canonical block header reported by two public Bitcoin sources. [Inclusion proof](receipts/bitcoin-direct-mainnet-inclusion.json). | 200 sats |

[Current machine-readable anchor status](https://staccs-triple-node.static.hf.space/happ/receipts/mainnet-status.json).

## Proposed hApp entry types

- **AgentKeyBindingV1**: DNA/app identity, purpose and version, existing agent public key and PQ public key, algorithm identifier, activation sequence and nonce. Both keys sign the same framed statement. Check the Ed25519 key against the independently known Holochain agent, rather than a key supplied only by the claim. Checkpoint the binding first; define rotation/revocation and retain the key history. The included synthetic cross-signature demo rejects a substituted PQ key, wrong agent and wrong app/network context. It is not integrated with Lair.
- **SignedClaimV1**: canonical versioned application bytes or their digest; app/epoch context, nonce, PQ key fingerprint, and ML-DSA signature. Preserve the normal Holochain signed action separately, and include the exact action/record bytes in the app-defined canonical envelope if the timestamp is meant to cover that signature too. The CLI hashes input files byte-for-byte; it does not normalize JSON or reserialize Holochain objects.
- **EpochCommitmentV1**: domain-separated sorted Merkle leaves made from signed claims, with separate Merkle node framing. Binds app ID, epoch ID, leaf count, and root. Any participant can publish a root. A root proves membership, not epoch completeness; specify how clients discover competing roots and omitted claims.
- **AnchorEvidenceV1**: anchor adapter and network, membership path, exact 36-byte payload, and the independently verified checkpoint. Keep Bitcoin and Qwencoin evidence separately typed; record whether the evidence is pending, confirmed, or invalidated. Integrity validation checks deterministic local entry rules; clients/auditors check external-chain evidence separately. Do not require external RPC calls from an integrity zome.

The prototype uses ML-DSA-65 signatures (3,309 bytes). [FIPS 204](https://csrc.nist.gov/pubs/fips/204/final) also defines the shorter 2,420-byte ML-DSA-44 option. [SLH-DSA](https://csrc.nist.gov/pubs/fips/205/final) is hash-based and generally larger; profile the DHT storage cost before choosing an algorithm. Keep PQ keys in a separate protected signer, not in DHT entries or distributed evidence.

## Production evidence sequence

1. Publish/retain the cross-signed binding and checkpoint it first. An independently witnessed date and trusted agent key are what distinguish a pre-break binding from one fabricated after a break.
2. Batch entries per epoch; extract the *binary* HAP1 payload with `node happ.mjs payload MANIFEST checkpoint.bin`.
3. Use an operator-reviewed [OpenTimestamps client](https://github.com/opentimestamps/opentimestamps-client): `ots stamp checkpoint.bin`, then `ots upgrade checkpoint.bin.ots`, and verify against a synced Bitcoin node. A pending calendar promise is not Bitcoin inclusion. Keep both exact bytes and the completed proof. The regtest demo uses direct OP_RETURN on Bitcoin, not a live calendar.
4. Once the Qwencoin mainnet path is proven and authorized, submit the same payload there. Retain its block reference, transaction, and inclusion proof. Validate from a trusted view of the chain and apply finality/reorg policy.
5. Store proof bundles as evidence entries. Disclose only what the verifier needs. Raw private entries can remain private; a timestamp is an upper bound in the sense of being committed by a publicly witnessed block, not an exact wall-clock timestamp or proof of the claim's truth.

Credits: [Triple Node](https://github.com/staccDOTsol/triple-node) for separating source, byte binding, and anchor inclusion.
