# chain-index

`chain-index` is a Python package for retrieving blockchain network metadata and common token information from local JSON snapshots.

It supports lookups by chain ID, chain name, alias, and short name, and exposes helpers for native, wrapped-native, and common token access.

## Installation

Install this MatrixA fork from its GitHub release in a fresh virtual environment.

```bash
python -m pip install "https://github.com/MatrixA/chain_index/releases/download/v0.2.2%2Bmatrixa.1/chain_index-0.2.2%2Bmatrixa.1-py3-none-any.whl"
```

The fork is based on 0.2.2 and shares the `chain_index` import name with
[upstream on PyPI](https://pypi.org/project/chain-index/). Upstream 0.3.0
also provides `constants`, `protocols` and an Ethereum WBTC entry that are
absent from this fork. Use separate environments if you need both.

Import the package as `chain_index`:

```python
from chain_index import get_chain_info, get_token_info, get_all_chain_tokens
```

## Quick Start

```python
from chain_index import get_chain_info, get_token_info, get_all_chain_tokens

ethereum = get_chain_info(1)
print(ethereum.name)
print(ethereum.nativeCurrency.symbol)

usdt = get_token_info(1, "USDT")
print(usdt.contract)

tokens = get_all_chain_tokens(1)
print(tokens.get_token("ETH").contract)
print(tokens.get_token("WETH").contract)

assert get_chain_info("0x3e7").name == "HyperEVM"
assert get_chain_info("Monad").chainId == 143
assert get_chain_info("matic").nativeCurrency.symbol == "POL"
```

## API Overview

### `get_chain_info(chain_identifier)`

Returns a `ChainInfo` model for a chain ID, decimal string, hex string, chain name, alias, or short name.

Lookups are case-insensitive. Explicit local aliases take priority over full names,
then short names. Ties within the same field follow source priority, mainnets
before testnets, then ascending ID. For example, `Blast` resolves to 81457 and
`Arc` to 5042. Use the integer ID to select a specific network.

The package builds two indexes over the local snapshot on import. Each lookup
returns an independent model, so changes to RPC lists or currencies stay local
to that result. No network access is required.

### `get_token_info(chain_id, symbol)`

Returns a `TokenInfo` model for a common token on the requested chain.

Common tokens are curated separately for six chains. A network can have chain
metadata and a native currency without an entry in the common token table.
Any included prices are static reference values.

### `get_chain_tokens(chain_id)`

Returns a dictionary of common token symbols to `TokenInfo` models for the requested chain.

### `get_all_chain_tokens(chain_id)`

Returns a `ChainTokens` helper that includes:

- the native token
- the wrapped native token when available
- all configured common tokens

`get_token(symbol)` is case-insensitive. When symbols overlap, the configured
common token wins, followed by the wrapped token and then the native token.

## Development

```bash
pip install -e ".[dev]"
pytest
```

## Snapshot and refresh

The bundled snapshot has **3,275 networks**. It includes 2,956 IDs from
[chainid.network](https://chainid.network/chains.json), 317 additional IDs from
[ChainList](https://chainlist.org/rpcs.json), Bitcoin (0) and Solana (-1). It
retains deprecated networks listed upstream. RPCs are published metadata and
may require credentials or be unavailable.

Two IDs use reviewed mainnet records in place of older testnets.

| Chain ID | Current network | Previous network |
| --- | --- | --- |
| 999 | [HyperEVM](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/hyperevm) | Wanchain Testnet |
| 10001 | [EthereumPoW](https://medium.com/%40ETHW/ethw-mainnet-info-released-d775865a05e6) | Smart Bitcoin Cash Testnet |

Both replacements use the official RPC. Old testnet names and RPCs are excluded.
Polygon now uses POL and Kaia uses KAIA. The legacy names `matic`,
`Klaytn Mainnet Cypress` and `Cypress` still resolve. Photon Testnet (54555)
has disappeared from both sources and was removed.

From a source checkout, preview the update and review any ID or name conflicts
before writing the snapshot.

```bash
python scripts/update_chains.py --dry-run --verbose
python scripts/update_chains.py
```

To replay a refresh offline, pass `--source-dir DIR` with the two original
feeds saved as `chains.json` and `rpcs.json`. The updater normalizes the
records, applies [local overrides](scripts/chain_overrides.json), checks IDs,
models and pinned network identities, then atomically replaces the snapshot.
It ignores volatile TVL data. Only the updater accesses the feeds.

## Performance

```bash
python benchmarks/benchmark.py --base origin/master --rounds 11
```

The benchmark runs the specified trusted Git revision and the working tree
with identical local data and alternating rounds. See the
[performance report](benchmarks/README.md) for latency, throughput, import
time, memory and the exact baseline commit.

## Contributing

Open an issue or submit a pull request in this repository.

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for notable changes.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
