"""Refresh the packaged snapshot. Only this maintenance command uses the network."""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from chain_index.core import ChainInfo, _build_indexes

SNAPSHOT = ROOT / "chain_index/data/chains.json"
OVERRIDES = Path(__file__).with_name("chain_overrides.json")
PRIMARY = "https://chainid.network/chains.json"
SECONDARY = "https://chainlist.org/rpcs.json"

# Ignore volatile feed fields (e.g. TVL) and never accept remote aliases.
FIELDS = (
    "name", "title", "chain", "icon", "rpc", "features", "faucets",
    "nativeCurrency", "infoURL", "shortName", "chainId", "networkId",
    "slip44", "ens", "explorers", "parent", "status", "redFlags", "isTestnet",
)


def read_source(url, source_dir):
    if source_dir:
        return json.loads((source_dir / url.rsplit("/", 1)[1]).read_bytes())
    request = Request(url, headers={"User-Agent": "chain-index snapshot updater"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def index_rows(rows, source):
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{source}: expected a non-empty array")
    result = {}
    for row in rows:
        key = row["chainId"]
        if type(key) is not int or key in result:
            raise ValueError(f"{source}: invalid or duplicate chainId {key!r}")
        result[key] = row
    return result


def normalize(raw):
    row = {k: raw[k] for k in FIELDS if k in raw}
    urls = raw["rpc"] + raw.get("wss", [])
    row["rpc"] = [item["url"] if isinstance(item, dict) else item for item in urls]
    if isinstance(row.get("icon"), dict):
        row["icon"] = row["icon"]["url"]
    if isinstance(row.get("faucets"), str):
        row["faucets"] = [row["faucets"]]
    return row


def build_snapshot(primary, secondary, config):
    overrides = {int(k): v for k, v in config["overrides"].items()}
    for key, patch in overrides.items():
        replacement = patch.get("useChainList", False)
        if replacement and not patch.get("reference"):
            raise ValueError(f"{key}: missing official reference for replacement")
        if key not in (secondary if replacement else primary):
            raise ValueError(f"{key}: missing from the expected source")

    # Rows are stored in lookup tie-break order. Sorting happens only on refresh.
    ordered = []
    for key in primary.keys() | secondary.keys():
        patch = overrides.get(key, {})
        use_secondary = key not in primary or patch.get("useChainList", False)
        raw = (secondary if use_secondary else primary)[key]
        row = normalize(raw)
        if patch:
            if (row["name"], row["nativeCurrency"]["symbol"]) != (patch["name"], patch["symbol"]):
                raise ValueError(f"{key}: unexpected identity, review chain_overrides.json")
            for field in ("alias", "wrapperNativeCurrency", "rpc"):
                if field in patch:
                    row[field] = patch[field]
        testnet = row.get("isTestnet", "testnet" in row["name"].lower())
        ordered.append(((use_secondary, testnet, key), row))

    rows = config["local"] + [row for _, row in sorted(ordered)]
    index_rows(rows, "merged snapshot")
    for row in rows:
        model = ChainInfo(**row)
        if not all(s.strip() for s in (model.name, model.shortName, model.nativeCurrency.symbol)):
            raise ValueError(f"{model.chainId}: empty name, shortName or currency symbol")
        if not 0 <= model.nativeCurrency.decimals <= 255:
            raise ValueError(f"{model.chainId}: invalid currency decimals")
        aliases = row.get("alias", [])
        if not isinstance(aliases, list) or not all(isinstance(a, str) and a.strip() for a in aliases):
            raise ValueError(f"{model.chainId}: invalid aliases")
    return rows


def report(old, rows, primary, secondary, verbose):
    before = index_rows(old, "previous snapshot")
    current, lookup = _build_indexes(rows)
    added = current.keys() - before.keys()
    removed = before.keys() - current.keys()
    changed = {k for k in before.keys() & current.keys() if before[k] != current[k]}
    print(f"{len(primary)} primary, {len(secondary.keys() - primary.keys())} extra, "
          f"{len(rows)} total. Added {len(added)}, changed {len(changed)}, removed {len(removed)}.")
    for label, keys in (("added", added), ("changed", changed), ("removed", removed)):
        if verbose or label == "removed":
            for key in sorted(keys):
                print(label, key, (current.get(key) or before[key])["name"])

    disagreements = 0
    for key in sorted(primary.keys() & secondary.keys()):
        a, b = primary[key], secondary[key]
        if a["name"] != b["name"] or a["nativeCurrency"]["symbol"] != b["nativeCurrency"]["symbol"]:
            disagreements += 1
            if verbose:
                symbols = (a["nativeCurrency"]["symbol"], b["nativeCurrency"]["symbol"])
                print(f"ID {key}: {a['name']} / {b['name']} -> {current[key]['name']} "
                      f"({symbols[0]} / {symbols[1]})")

    names = defaultdict(set)
    for row in rows:
        for text in (row["name"], row["shortName"], *row.get("alias", ())):
            names[text.lower()].add(row["chainId"])
    collisions = {name: ids for name, ids in names.items() if len(ids) > 1}
    print(f"Conflicts: {disagreements} source names/symbols, {len(collisions)} lookup keys.")
    if verbose:
        for name, ids in sorted(collisions.items()):
            print(f"{name}: {sorted(ids)} -> {lookup[name]['chainId']}")


def update(snapshot=SNAPSHOT, overrides=OVERRIDES, source_dir=None, dry_run=False, verbose=False):
    primary = index_rows(read_source(PRIMARY, source_dir), PRIMARY)
    secondary = index_rows(read_source(SECONDARY, source_dir), SECONDARY)
    rows = build_snapshot(primary, secondary, json.loads(overrides.read_bytes()))
    original = snapshot.read_bytes()
    report(json.loads(original), rows, primary, secondary, verbose)
    result = (json.dumps(rows, indent=4, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    if result == original:
        print("Already up to date.")
        return
    if dry_run:
        print("Dry run, no changes written.")
        return
    tmp = NamedTemporaryFile(dir=str(snapshot.parent), delete=False)
    path = Path(tmp.name)
    try:
        with tmp:
            tmp.write(result)
        path.chmod(snapshot.stat().st_mode)
        path.replace(snapshot)
    finally:
        if path.exists():
            path.unlink()
    print(f"Updated {snapshot}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing")
    parser.add_argument("--verbose", action="store_true", help="List individual changes and conflicts")
    parser.add_argument("--source-dir", type=Path, help="Read local chains.json and rpcs.json instead")
    try:
        update(**vars(parser.parse_args()))
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(f"Refresh failed: {error}")
