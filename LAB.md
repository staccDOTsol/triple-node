# Triple Node receipt lab

Private test chains: Bitcoin Core 29.0 regtest, HoloSol local validator, Qwencoin node-14 regtest. Fresh ledgers, loopback only, a unique receipt run ID, and no public-chain traffic. This is signet-like isolation, not BIP 325 Signet consensus.

- Bitcoin: SHA-256d block-header ID, byte match against the active chain, plus two later blocks.
- HoloSol: local finalized RPC slot and blockhash matched to the node's frozen-bank hash log. Single-node observation, not independent quorum or certificate verification.
- Qwencoin: confirmed test transaction should contain OP_RETURN TNR1 plus receipt digest. This is a data anchor, not an ord inscription or covenant.
- Digest: compare node-14 libqsha, the compiled model circuit evaluator, with standard SHA-256. Alter the bank hash to check binding; rehash it to check that valid binding cannot establish source truth.

Encoding: domain TripleNode/receipt/v1 plus NUL, run ID (32 bytes), BTC genesis (32, display order), height (big-endian u64), header (80), Solana genesis (32), slot (big-endian u64), bank hash (32), blockhash (32). Solana hashes are base58-decoded.

Rerun in an isolated Linux container with Python 3.11+, fresh ledger paths, no production mounts or external network. Put Bitcoin Core bitcoind and bitcoin-cli in bin/btc/ and extract the Qwencoin release into bin/qwc/, stripping its top-level folder.

    python3 lab.py --work /tmp/new-triple-lab --port-base 29100 --holosol-validator /opt/holosol/bin/solana-test-validator

Test inputs:
- https://bitcoincore.org/bin/bitcoin-core-29.0/bitcoin-29.0-x86_64-linux-gnu.tar.gz : a681e4f6ce524c338a105f214613605bac6c33d58c31dc5135bbc02bc458bb6c
- https://github.com/staccDOTsol/qwencoin/releases/download/node-14/qwencoin-node-linux-x86_64.tar.gz : f38b7a89b7b20c0106898b7107b9ba0bb014567d6fe717b5af4a12afd3a2bcfb
- AMD local HoloSol portability image: sha256:fade139e96b27a0a944a251406787bd50d59b17be2b4b144cb5f2396cc5196b0
