# Batch receipts, not blockchains

**HoloSol is Solana in the house. Verify on your nodes; publish one receipt for the batch.**

The batching CLI creates one 36-byte payload for up to 65,536 receipts. It checks a running local Bitcoin node, then matches each Solana block to the frozen bank logged by a healthy local HoloSol node. It requires at least six Bitcoin confirmations on mainnet (three on regtest), rejects initial Bitcoin sync and mismatched genesis IDs, and aborts if its Bitcoin tip anchor reorganizes. Unique heights and slots are checked once per batch. This is a required rule for emitting a batch payload, not a change to either source chain's consensus.

The published AMD fixture batched four live regtest observations into Qwencoin block 102. The verifier accepted the included receipt and rejected a mutated copy. A separate 4,096-leaf synthetic load test produced a 36-byte payload and 12 sibling hashes (384 bytes). The Qwencoin circuit verified parity on the batch commitment; ordinary SHA-256 builds the tree. The load test does not measure sustained node RPC, mainnet fee throughput, or archive retention.

## Replay a receipt

    python3 batch.py prove evidence/batch.json 1 member-check.json
    python3 batch.py verify member-check.json --expected-payload 544e423147babdf87088cf74d95c5895c73849536c4732afe516d36b250b24dc2bd6a1cb

The payload above matches the recorded **regtest** anchor. For your own use get the expected bytes independently from a confirmed Qwencoin output. A membership proof does not prove inclusion on Qwencoin, publisher identity, payload availability, or Bitcoin/Solana finality on its own.

## Build with your own source nodes

    python3 batch.py build observations.json batch.json --network mainnet       --btc-cli /path/to/bitcoin-cli --btc-datadir /path/to/bitcoin       --btc-rpc-port 8332 --holo-ledger /path/to/holosol-ledger       --holo-rpc-port 8899 --qsha-library /path/to/libqsha.so

Supply a JSON array of v1 observations; see `evidence/batch.json` for the field layout. The command uses loopback RPC, requires recent local frozen-bank logs, and fails closed on missing or conflicting evidence. It never signs or broadcasts. Store the batch manifest so others can construct proofs. No mainnet batch was posted as part of this release.

Pairs are sorted by SHA-256(0x00 || 0x01 || ReceiptV1Bytes), rejecting duplicate leaves. Internal nodes use SHA-256(0x01 || left || right); duplicate the last leaf of an odd-width level. The anchor payload is ASCII TNB1 plus SHA-256(domain || network byte || u32 big-endian leaf count || root). The domain is TripleNode/batch/v1 followed by NUL. Network bytes: 01 mainnet, 02 regtest.

[EVM observer](EVM.md) is a separate read-only preview. It does not insert EVM leaves into this format or claim rollup settlement.

**One root on Qwencoin. The evidence stays available to verify.**
