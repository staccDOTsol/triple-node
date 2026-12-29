> **Support independent research (one-time or monthly):** [Sponsor on GitHub Sponsors](https://github.com/sponsors/staccDOTsol)

<a href="https://fullstacc.fun"><img src="https://fullstacc.fun/hero.svg" alt="FullStacc Radio — Night Shift 24/7. Listen live." width="100%"></a>

▶ **[Listen live — FullStacc Radio 24/7](https://fullstacc.fun)** · [Embed the player](https://fullstacc.fun/embed) · [Stream URL](https://fullstacc.fun/stream)

---

# Triple Node

**Quantum-resistant receipts. Zero source-chain forks.**

Bitcoin and HoloSol check their own chains. Qwencoin anchors one SHA-256 receipt for what they observed, computed by a circuit compiled into model weights. No bridge, watchtower, or rule change on either source chain.

## HoloSol is Solana in the house

HoloSol runs the Solana mainnet protocol through an Agave fork. The fork changes how your node stores and serves evidence, not which chain it follows. It keeps a compact index in memory, puts account rows on NVMe, seals account history into local E8-LZ4 archives, and cuts redundant gossip. That gives an operator a path to verify locally instead of renting somebody else's view through RPC.

The project's [Frankfurt measurements](https://github.com/staccDOTsol/agave/blob/main/STATUS.md#mainnet-and-rpc) show one live mainnet run with the archive enabled, a hard cap of **8 cores / 32 GiB**, zero swap, roughly **35 Mbps down / 4.2 Mbps up**, and **2,759 of 2,759** successful live and historical RPC requests during the test. That's a measured server workload with home-class CPU and RAM limits. It doesn't establish sustained voting, full RPC indexing, unlimited retention, or Wi-Fi operation on every home machine.

The point: **Solana's verification doesn't have to be a service you rent.** NVMe capacity, retention and operational stability are still real constraints. Triple Node uses a local check when available, then anchors the resulting receipt independently.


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

## Verify more than one receipt

The [batching CLI](BATCH.md) packs four verified observations into one tested Qwencoin regtest anchor and proves individual membership. The [EVM observer](EVM.md) reads explicit chain IDs and finalized block hashes without paying, signing, or anchoring.

## EVM mainnet receipt demo

One batch binds finalized-tag public RPC observations from Arbitrum One (block **531,620,761**), Base (**68,001,622**), and OP Mainnet (**160,595,907**). A second Arbitrum endpoint returned the same block hash and state root. The model circuit and ordinary SHA-256 produced the same batch digest; changing a state root or dropping a chain broke the match.

[View the demo data and digest](evm-mainnet-demo.json) · [Check the evidence and its limits](EVM.md#three-chain-demo).

These are public RPC observations. They are not independent consensus verification or proof of Ethereum L1 settlement. Nothing was signed, paid for, or anchored on mainnet.

## Try the release

- [Hugging Face replay and card](https://huggingface.co/spaces/staccs/triple-node)
- [Hugging Face collection](https://huggingface.co/collections/staccs/triple-node-quantum-resistant-receipts-6b18d72800d4496771ff8a02)
- [Docker Hub tags](https://hub.docker.com/r/jrsdunn/triple-node/tags)

**The easy check: reproduce the digest. The important check: prove the data came from the chain. Triple Node keeps the two separate.**

[**hApp receipt kit**](happ/HAPP.md): ML-DSA signed claims, Merkle membership, and identical 36-byte checkpoints on isolated Bitcoin and Qwencoin regtest nodes. [View the regtest evidence](happ/receipts/results.json). [Current mainnet checkpoint status](https://staccs-triple-node.static.hf.space/happ/receipts/mainnet-status.json).
