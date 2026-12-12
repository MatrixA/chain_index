"""Compare the working tree against a trusted Git ref on the same local JSON."""
import argparse
import hashlib
import json
import math
import os
import platform
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
SEED = 42
SAMPLES = 128


def workloads(api):
    chains = api.core.CHAINS

    rng = random.Random(SEED)
    # A few names resolve differently by design. Only time unambiguous keys.
    occurrences = Counter(
        key for row in chains
        for key in {s.lower() for s in [row["name"], row["shortName"], *row.get("alias", ())]}
    )
    unique = [r for r in chains if r["chainId"] > 0 and
              occurrences[r["name"].lower()] == occurrences[r["shortName"].lower()] == 1]
    sample = rng.sample(unique, SAMPLES)
    ids = [r["chainId"] for r in sample]
    names = [r["name"] for r in sample]
    shorts = [r["shortName"] for r in sample]
    tail = [r["name"] for r in rng.sample(unique[-(len(unique) // 10):], SAMPLES)]
    mixed = []
    quarter = SAMPLES // 4
    for i in range(quarter):
        mixed.extend([rng.choice([1, 10, 56, "Ethereum"]), ids[i],
                      rng.choice([str(ids[i + quarter]), hex(ids[i + quarter])]),
                      rng.choice([names[i + 2 * quarter], shorts[i + 2 * quarter]])])
    rng.shuffle(mixed)
    lookup = api.get_chain_info
    tokens = api.get_all_chain_tokens(1)
    hot_samples = SAMPLES * 16

    def miss(key):
        try:
            lookup(key)
        except api.ChainNotFoundError:
            return
        raise AssertionError(f"Unexpected match for {key}")

    return {
        "Mixed": (lookup, mixed),
        "Integer": (lookup, ids),
        "Decimal": (lookup, [str(i) for i in ids]),
        "Hex": (lookup, [hex(i) for i in ids]),
        "Full name": (lookup, names),
        "Short name": (lookup, shorts),
        "Last 10% by name": (lookup, tail),
        "Missing name": (miss, [f"missing-network-{i}" for i in range(SAMPLES)]),
        "Ethereum ID": (lookup, [1] * hot_samples),
        "Ethereum alias": (lookup, ["Ethereum"] * hot_samples),
        "All tokens (ETH)": (api.get_all_chain_tokens, [1] * hot_samples),
        "All tokens (Arbitrum)": (api.get_all_chain_tokens, [42161] * SAMPLES),
        "Common USDC": (lambda s: api.get_token_info(1, s), ["USDC"] * hot_samples),
        "ChainTokens.get_token": (tokens.get_token, ["ETH", "weth", "USDC", "USDT"] * (hot_samples // 4)),
    }


def summary(samples):
    values = sorted(samples)
    return {"median": statistics.median(values), "p95": values[math.ceil(len(values) * .95) - 1]}


def measure(rounds):
    # Both packages use relative imports. Keep their modules separate but
    # alternate the order each round to balance CPU frequency and load.
    from base import chain_index as base
    from head import chain_index as head

    cases = {"base": workloads(base), "head": workloads(head)}
    results = {"base": {}, "head": {}}
    for label in cases["base"]:
        latencies = {"base": [], "head": []}
        rates = {"base": [], "head": []}
        for cycle in range(rounds + 1):
            order = ("base", "head") if cycle % 2 else ("head", "base")
            for variant in order:
                fn, values = cases[variant][label]
                if not cycle:
                    for arg in values:
                        fn(arg)
                    continue
                samples = latencies[variant]
                for arg in values:
                    start = perf_counter_ns()
                    fn(arg)
                    samples.append((perf_counter_ns() - start) / 1000)
                # Batch separately so per-query timer calls don't affect throughput.
                start = perf_counter_ns()
                for arg in values:
                    fn(arg)
                rates[variant].append(len(values) * 1e9 / (perf_counter_ns() - start))
        for variant in cases:
            stats = summary(latencies[variant])
            stats["qps"] = statistics.median(rates[variant])
            results[variant][label] = stats
    return results


def git(*args):
    return subprocess.check_output(["git", *args], cwd=str(ROOT))


def prepare(directory, ref):
    package = directory / "chain_index"
    package.mkdir(parents=True)
    (directory / "__init__.py").touch()
    for name in ("__init__.py", "core.py", "exceptions.py"):
        path = "chain_index/" + name
        data = git("show", f"{ref}:{path}") if ref else (ROOT / path).read_bytes()
        (package / name).write_bytes(data)
    shutil.copytree(str(ROOT / "chain_index/data"), str(package / "data"))


def worker(directory, code):
    env = dict(os.environ, PYTHONHASHSEED="42")
    env.pop("PYTHONPATH", None)
    return json.loads(subprocess.check_output([sys.executable, "-B", "-c", code],
                                               cwd=str(directory), env=env))


def compare(temp, ref, rounds):
    variants = [temp / "base", temp / "head"]
    prepare(variants[0], ref)
    prepare(variants[1], None)
    timings = {path: [] for path in variants}
    cold = ("from time import perf_counter_ns as clock; start=clock(); "
            "import chain_index; print((clock()-start)/1e6)")
    for cycle in range(rounds + 1):
        for path in variants[::1 if cycle % 2 else -1]:
            value = worker(path, cold)
            if cycle:
                timings[path].append(value)

    cases = worker(temp, f"import runpy, json; script=runpy.run_path({str(Path(__file__).resolve())!r}); "
                         f"print(json.dumps(script['measure']({rounds})))")
    result = {}
    for path in variants:
        # Measure memory separately so allocation tracing cannot affect timings.
        memory = worker(path, "import tracemalloc; tracemalloc.start(); import chain_index; "
                              "print(tracemalloc.get_traced_memory()[0]/(1024*1024))")
        result[path.name] = {"import_ms": summary(timings[path]), "retained_mib": memory, "cases": cases[path.name]}
    return result


def main():
    import pydantic

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="origin/master", help="Trusted ref to execute")
    parser.add_argument("--rounds", type=int, default=9)
    parser.add_argument("--json", type=Path, help="Save results for a report")
    args = parser.parse_args()
    if args.rounds < 7:
        parser.error("Use at least 7 rounds")
    ref = git("rev-parse", "--verify", args.base + "^{commit}").decode().strip()
    cache = ROOT / ".context/tmp"
    with tempfile.TemporaryDirectory(dir=str(cache) if cache.is_dir() else None) as tmp:
        results = compare(Path(tmp), ref, args.rounds)
    data = (ROOT / "chain_index/data/chains.json").read_bytes()
    results.update(base_commit=ref, snapshot_sha256=hashlib.sha256(data).hexdigest(),
                   chains=len(json.loads(data)), python=platform.python_version(), platform=platform.platform(),
                   pydantic=pydantic.VERSION, rounds=args.rounds, samples=SAMPLES, seed=SEED)
    if args.json:
        args.json.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"{ref[:8]} vs working tree, {results['chains']} chains, {args.rounds} rounds")
    print("Case                  | Median us (base / head) | P95 us (base / head) | QPS (base / head) | Speedup")
    for name, a in results["base"]["cases"].items():
        b = results["head"]["cases"][name]
        print(f"{name:21} | {a['median']:9.3f} / {b['median']:8.3f}  | "
              f"{a['p95']:9.3f} / {b['p95']:7.3f} | {a['qps']:8,.0f} / {b['qps']:10,.0f} | "
              f"{a['median'] / b['median']:.2f}x")
    for label in ("base", "head"):
        value = results[label]
        print(f"{label}: import {value['import_ms']['median']:.2f} ms "
              f"(p95 {value['import_ms']['p95']:.2f} ms), retained {value['retained_mib']:.2f} MiB")


if __name__ == "__main__":
    main()
