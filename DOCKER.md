# Triple Node Docker targets

This is a disposable **Linux/amd64** lab, not a validator deployment. Nothing is published to mainnet. Qwencoin transaction acceptance in regtest is an anchor for the receipt, not a claim about source-chain consensus or a production archive cold restore.

## Build in an allowlisted context

Use a release checkout with only the tracked lab/observer sources. For a development checkout with ledgers, first copy only `Dockerfile`, `lab.py`, `receipt.py`, and `live_probe.py` into a fresh build directory. Never send existing ledgers or keypairs to the Docker builder.

A full build needs the verified HoloSol image reference. The build intentionally fails if the supplied image lacks the HoloSol test validator and its license. A portable candidate that still fails a cold snapshot test may be useful in a private, short smoke run; it is not an acceptable published default.

```sh
docker build --platform linux/amd64 --target lab \
  --build-arg HOLOSOL_IMAGE='jrsdunn/solana-classic-validator@sha256:<verified-portable-digest>' \
  -t triple-node:lab .
```

Bitcoin Core 29.0 and Qwencoin node-14 downloads have pinned SHA-256 checksums. HoloSol's bundled license stays in `/opt/holosol/LICENSE`; Bitcoin Core and Qwencoin notices are under `/opt/triple-node/share/licenses/`, with additional Qwencoin bundled-library notices in `/opt/triple-node/bin/qwc/lib/LICENSES.txt`.

## Run the full local receipt lab

```sh
docker run --rm --init --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --memory 8g --cpus 3 --pids-limit 1024 \
  --ulimit nofile=1000000:1000000 \
  --tmpfs /tmp:rw,nosuid,nodev,noexec,size=3g,mode=1777 \
  triple-node:lab
```

Default mode, also written `--regtest`, runs Bitcoin and Qwencoin regtest with fresh wallets and a HoloSol local validator on loopback inside the container. Regtest refuses to start unless it sees only the loopback interface; use Docker `--network none`. No production mounts, port mappings, or persistent Docker volumes are needed. The container runs as an unprivileged UID and prints the proof JSON to stdout. Test ledgers and keys disappear when the container exits.

## Optional public-network observation

Use `--devnet`, `--testnet`, or `--mainnet` with an egress-enabled container and **no secrets or host mounts**. These modes only read the selected Solana RPC. They do not start a Bitcoin or Qwencoin node, mine, sign, create a wallet, broadcast, or create an anchor. A Solana RPC blockhash is not a HoloSol bank hash.

The standalone observer target does not need a HoloSol image, daemon binaries, or a writable filesystem:

```sh
docker build --target observer -t triple-node:observer .
docker run --rm --read-only --cap-drop ALL --security-opt no-new-privileges \
  triple-node:observer --devnet
docker run --rm --read-only --cap-drop ALL --security-opt no-new-privileges \
  triple-node:observer --testnet
docker run --rm --read-only --cap-drop ALL --security-opt no-new-privileges \
  triple-node:observer --mainnet
```
