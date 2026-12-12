"""Use small offline feeds so sync failures can never touch the real snapshot."""
import json
from pathlib import Path

import pytest

from chain_index.core import _build_indexes
from scripts import update_chains as sync


def row(key, name, short_name="same", **extra):
    return {
        "chainId": key, "name": name, "shortName": short_name,
        "nativeCurrency": {"name": "Coin", "symbol": "COIN", "decimals": 18},
        "rpc": ["https://primary.example"], **extra,
    }


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def feeds(tmp_path):
    main = [row(1, "Main"), row(2, "Old Testnet", "old", alias=["legacy"])]
    other = [
        row(1, "Ignored", "ignored", alias=["Main"]),
        row(2, "Replacement", "new", rpc=[{"url": "https://new.example"}]),
        row(3, "Supplement", "extra", rpc=[{"url": "https://node.example"}],
            wss=["wss://node.example"], faucets="https://faucet.example",
            icon={"url": "ipfs://icon"}, tvl=100, alias=["Main"]),
    ]
    config = {
        "local": [row(0, "Local", "local")],
        "overrides": {
            "1": {"name": "Main", "symbol": "COIN", "alias": ["PRIMARY"]},
            "2": {"name": "Replacement", "symbol": "COIN", "useChainList": True,
                  "reference": "https://official.example"},
        },
    }
    write(tmp_path / "chains.json", main)
    write(tmp_path / "rpcs.json", other)
    write(tmp_path / "config.json", config)
    write(tmp_path / "out.json", [row(1, "Prior"), row(4, "Removed")])
    return dict(snapshot=tmp_path / "out.json", overrides=tmp_path / "config.json", source_dir=tmp_path)


def test_preview_merge_and_idempotence(feeds, capsys):
    output = feeds["snapshot"]
    original = output.read_bytes()
    sync.update(**feeds, dry_run=True, verbose=True)
    assert output.read_bytes() == original
    report = capsys.readouterr().out
    assert "Added 3, changed 1, removed 1" in report
    assert "Old Testnet / Replacement -> Replacement" in report

    sync.update(**feeds)
    result = output.read_bytes()
    by_id, by_text = _build_indexes(json.loads(result))
    assert set(by_id) == {0, 1, 2, 3}
    assert by_text["primary"]["chainId"] == 1
    assert by_text["main"]["chainId"] == 1
    assert by_id[2]["rpc"] == ["https://new.example"]
    assert not {"legacy", "old", "ignored"} & by_text.keys()
    assert by_id[3]["rpc"] == ["https://node.example", "wss://node.example"]
    assert by_id[3]["faucets"] == ["https://faucet.example"]
    assert by_id[3]["icon"] == "ipfs://icon"
    assert "tvl" not in by_id[3] and "alias" not in by_id[3]

    sync.update(**feeds)
    assert output.read_bytes() == result
    assert "Already up to date" in capsys.readouterr().out


def test_tie_breaks_are_independent_of_input_order():
    primary = {20: row(20, "First Testnet", "a"), 30: row(30, "Main", "b")}
    secondary = {1: row(1, "Another", "a"), 2: row(2, "Extra Testnet", "x", isTestnet=True),
                 4: row(4, "Larger", "x"), 3: row(3, "Smaller", "x")}
    config = {"local": [], "overrides": {}}
    rows = sync.build_snapshot(primary, secondary, config)
    assert rows == sync.build_snapshot(primary, dict(reversed(list(secondary.items()))), config)
    _, lookup = _build_indexes(rows)
    assert lookup["a"]["chainId"] == 20
    assert lookup["x"]["chainId"] == 3


@pytest.mark.parametrize("bad", [
    [], [row(1, "Main"), row(1, "Duplicate")], [row("1", "Main")],
    [row(1, "Reused")], [row(1, "Main", nativeCurrency={})],
    [row(1, "Main", rpc=[{}])], [row(1, "Main", ""), row(2, "Other")],
])
def test_invalid_input_preserves_original(feeds, bad):
    output = feeds["snapshot"]
    original = output.read_bytes()
    write(feeds["source_dir"] / "chains.json", bad)
    with pytest.raises((KeyError, ValueError)):
        sync.update(**feeds)
    assert output.read_bytes() == original


def test_missing_replacement_never_falls_back_to_obsolete_data(feeds):
    original = feeds["snapshot"].read_bytes()
    write(feeds["source_dir"] / "rpcs.json", [row(3, "Other")])
    with pytest.raises((KeyError, ValueError)):
        sync.update(**feeds)
    assert feeds["snapshot"].read_bytes() == original


@pytest.mark.parametrize("stage", ["download", "replace"])
def test_failures_leave_no_partial_files(feeds, stage, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("test failure")

    directory = feeds["source_dir"]
    original = {p: p.read_bytes() for p in directory.iterdir()}
    if stage == "download":
        monkeypatch.setattr(sync, "urlopen", fail)
        feeds["source_dir"] = None
    else:
        monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError, match="test failure"):
        sync.update(**feeds)
    assert {p: p.read_bytes() for p in directory.iterdir()} == original


def test_duplicate_local_id_and_unverified_override_are_rejected(feeds):
    config = json.loads(feeds["overrides"].read_bytes())
    original = feeds["snapshot"].read_bytes()
    del config["overrides"]["2"]["reference"]
    write(feeds["overrides"], config)
    with pytest.raises(ValueError, match="official reference"):
        sync.update(**feeds)
    del config["overrides"]["2"]
    config["local"] = [row(1, "Duplicate")]
    write(feeds["overrides"], config)
    with pytest.raises(ValueError, match="duplicate chainId"):
        sync.update(**feeds)
    assert feeds["snapshot"].read_bytes() == original
