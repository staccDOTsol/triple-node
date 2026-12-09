# Read-only EVM observations

The EVM observer emits one chain-specific observation. It does not use a wallet,
sign transactions, run a node, or write an anchor. There is no default chain
or RPC; supply an exact chain ID and full genesis block hash from trusted
chain configuration. If either does not match, the probe stops before any
finalized block read.

```sh
python3 evm_probe.py --rpc-url "$EVM_RPC_URL" --chain-id "$EVM_CHAIN_ID" --genesis-hash "$EVM_GENESIS_HASH"
```

It uses only `eth_chainId` and `eth_getBlockByNumber`. It requests
`finalized` and confirms that a numeric-height lookup returns the same height,
block hash, and state root from the selected RPC. Unsupported tags, unavailable
genesis, malformed results, inconsistent blocks, and HTTP 402 all fail
closed. The observer does not follow redirects, pay x402, or fall back to
`latest`. An RPC can lie consistently, so matching replies alone do not prove
canonical state. For a rollup or other EVM network the execution state root is
an **RPC observation**, not proof of L1 settlement, finality, or withdrawal
availability.

## Operator-controlled Ethereum Mainnet client pair

For an opt-in cross-check using your own synchronized Ethereum execution and
consensus clients, provide both loopback endpoints:

```sh
python3 evm_probe.py \
  --rpc-url http://127.0.0.1:8545 --chain-id 1 \
  --genesis-hash 0xd4e56740f876aef8c010b86a40d5f56745a118d0906a34e69aec8c0db1cb8fa3 \
  --beacon-url http://127.0.0.1:5052
```

The optional Beacon cross-check is limited to Ethereum Mainnet's exact
execution genesis pin and two loopback origins. It asks the Beacon API for
its finalized block, requires an explicitly non-optimistic execution result,
and checks the execution payload's height, block hash, and state root against
the local execution response. It remains evidence from the operator's own
clients, not independent consensus verification. A loopback proxy to a
third-party provider does not satisfy that operator-controlled trust policy.
A boundary race can cause a clean mismatch; rerun after the clients agree.

References: [Ethereum JSON-RPC](https://ethereum.org/developers/docs/apis/json-rpc/),
[go-ethereum genesis pin](https://github.com/ethereum/go-ethereum/blob/master/params/config.go),
[Beacon API finalized block schema](https://github.com/ethereum/beacon-APIs/blob/master/apis/beacon/blocks/block.v2.yaml).

Run tests with `python3 -B -m unittest -v test_evm_probe`.
