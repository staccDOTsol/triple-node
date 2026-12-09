# Triple Node

**Quantum-proofing the receipt. Zero forks.**

Bitcoin and HoloSol check their own chains. Qwencoin anchors one SHA-256 receipt for what they observed, computed by a circuit compiled into model weights. No bridge, watchtower, or rule change on either source chain.

## What actually ran

On AMD, a fresh Bitcoin regtest block and a finalized HoloSol local slot produced a 278-byte receipt. The model circuit and ordinary SHA-256 agreed. Qwencoin regtest included the anchor at height 102. The harness rejected both altered bytes and a false bank-hash claim that was correctly rehashed.

- [Full test receipt](proof.json)
- [Rerun the lab](LAB.md)

This is a local proof of hash binding and regtest inclusion, not a public Signet deployment, a bridge, a consensus verifier, or quantum protection for existing wallets. Source finality and the anchor chain still have their own security assumptions.

## Observe a public Solana network

    python3 live_probe.py --devnet
    python3 live_probe.py --testnet
    python3 live_probe.py --mainnet

All three flags were exercised on AMD against the official RPCs. They read a finalized Solana blockhash, verify the selected cluster's genesis, and never sign, spend, or create an anchor. [Network details](NETWORKS.md).

## Try the release

- [Hugging Face replay and card](https://huggingface.co/spaces/staccs/triple-node)
- [Hugging Face collection](https://huggingface.co/collections/staccs/triple-node-quantum-resistant-receipts-6b18d72800d4496771ff8a02)
- [Docker Hub tags](https://hub.docker.com/r/jrsdunn/triple-node/tags)

**The easy check: reproduce the digest. The important check: prove the data came from the chain. Triple Node keeps the two separate.**

