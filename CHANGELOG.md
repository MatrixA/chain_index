# Changelog

All notable changes to this project will be documented in this file.

## 0.2.2+matrixa.1 — 2026-12-12

GitHub release of the MatrixA fork based on the upstream 0.2.2 codebase.

### Changed

- Refreshed the offline snapshot from 1,751 to 3,275 networks. Added 1,525 IDs,
  updated 342 records and removed Photon Testnet (54555).
- Updated Polygon to POL and Klaytn to Kaia. Legacy names still work.
- IDs 999 and 10001 now return HyperEVM and EthereumPoW respectively. The old
  testnet names and endpoints no longer resolve through those IDs.
- Explicit aliases and full names take precedence over short names. In
  particular, Blast resolves to 81457 and Arc to 5042.
- Indexed chain IDs and names at import. Token containers now look up a single
  symbol directly, including mixed-case native symbols such as tBNB.

### Added

- Manual two-source snapshot refresh with offline replay, dry runs, validation,
  conflict reporting and atomic writes.
- Reproducible [lookup and startup benchmarks](benchmarks/README.md).

### Fixed

- Isolated mutable ENS dictionaries between queries under Pydantic 1.
- Removed the implicit `numpy` runtime dependency by using standard-library numeric type checks.
- Restored native token lookup in `get_all_chain_tokens()` and `ChainTokens.get_token()`.
- Removed import-time global logging configuration from the library module.
- Aligned the exported package version with the project metadata.
- Restored Python 3.7-compatible type annotations in the public models.

### Docs

- Rewrote the README with installation, usage, and API overview sections.
- Added this changelog so repository links resolve correctly.
