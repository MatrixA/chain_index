import pytest
import logging
from chain_index import get_chain_info, ChainInfo, ChainNotFoundError
from chain_index.core import CHAINS  # Import CHAINS to check for non-existent IDs

logger = logging.getLogger(__name__)

def test_get_chain_info_by_id():
    ethereum = get_chain_info(1)
    assert isinstance(ethereum, ChainInfo)
    assert ethereum.name == "Ethereum Mainnet"
    assert ethereum.chainId == 1
    assert ethereum.nativeCurrency.symbol == "ETH"

def test_get_chain_info_by_name():
    polygon = get_chain_info("Polygon Mainnet")
    assert isinstance(polygon, ChainInfo)
    assert polygon.chainId == 137
    assert polygon.nativeCurrency.symbol == "POL"
    assert get_chain_info("MATIC").chainId == 137

def test_get_chain_info_case_insensitive():
    bsc = get_chain_info("binance smart chain")
    assert isinstance(bsc, ChainInfo)
    assert bsc.chainId == 56

def test_chain_not_found():
    # Find a chain ID that doesn't exist
    non_existent_id = max(chain['chainId'] for chain in CHAINS) + 1
    
    logger.info(f"Testing non-existent chain ID: {non_existent_id}")
    with pytest.raises(ChainNotFoundError):
        get_chain_info(non_existent_id)

    logger.info("Testing non-existent chain name")
    with pytest.raises(ChainNotFoundError):
        get_chain_info("NonexistentChain")

def test_chain_info_attributes():
    ethereum = get_chain_info(1)
    expected_attributes = [
        'name', 'chain', 'chainId', 'networkId', 'rpc', 'faucets',
        'nativeCurrency', 'infoURL', 'shortName', 'explorers', 'icon'
    ]
    for attr in expected_attributes:
        assert hasattr(ethereum, attr)

def test_get_chain_by_short_name():
    ethereum = get_chain_info("eth")
    assert isinstance(ethereum, ChainInfo)
    assert ethereum.chainId == 1

def test_incomplete_chain_info():
    assert get_chain_info(402).chain is None


@pytest.mark.parametrize("key", [8217, "kaia", "Klaytn Mainnet Cypress", "CYPRESS"])
def test_kaia_legacy_names(key):
    chain = get_chain_info(key)
    assert (chain.chainId, chain.name, chain.nativeCurrency.symbol) == (8217, "Kaia Mainnet", "KAIA")


def test_every_chain_and_numeric_representation():
    assert len(CHAINS) == len({row["chainId"] for row in CHAINS})
    assert max(row["chainId"] for row in CHAINS) > 2**40
    assert any(row.get("status") == "deprecated" for row in CHAINS)
    for row in CHAINS:
        key = row["chainId"]
        expected = ChainInfo(**row)
        for value in (key, str(key), hex(key)):
            assert get_chain_info(value) == expected


@pytest.mark.parametrize("key, expected", [
    ("SOL", -1), ("btc", 0), ("Ether", 1), ("op", 10), ("BSC", 56),
    ("0X89", 137), ("000137", 137), ("0xl3", 7117),
    ("Blast", 81457), ("Arc", 5042), ("RealChain Mainnet", 121),
    ("anubi", 6714), ("ANUBIS Testnet", 2526), ("Monad", 143),
    ("Unichain", 130), ("Sonic", 146), ("abstract", 2741), ("tempo", 4217),
    ("MegaETH", 4326), ("plasma", 9745), ("Ink", 57073), ("berachain", 80094),
])
def test_lookup_priority_and_coverage(key, expected):
    assert get_chain_info(key).chainId == expected


@pytest.mark.parametrize("key, chain_id, symbol, rpc", [
    ("0X3E7", 999, "HYPE", "https://rpc.hyperliquid.xyz/evm"),
    ("EthereumPoW", 10001, "ETHW", "https://mainnet.ethereumpow.org"),
])
def test_replaced_testnets(key, chain_id, symbol, rpc):
    chain = get_chain_info(key)
    assert (chain.chainId, chain.nativeCurrency.symbol, chain.rpc) == (chain_id, symbol, [rpc])


@pytest.mark.parametrize("key", [
    54555, "twan", "Wanchain Testnet", "smartbchtest", "Smart Bitcoin Cash Testnet",
    "0x", "0xnope", "1.0", "", None, 1.0, [], 2**200,
])
def test_unknown_and_invalid_identifiers(key):
    with pytest.raises(ChainNotFoundError):
        get_chain_info(key)


def test_results_do_not_share_mutable_fields():
    chain = get_chain_info(1)
    chain.name = "changed"
    chain.nativeCurrency.symbol = "changed"
    chain.wrapperNativeCurrency.contract = "changed"
    chain.rpc.clear()
    chain.faucets.append("changed")
    chain.ens.clear()
    chain.explorers[0].url = "changed"
    fresh = get_chain_info("eth")
    assert fresh.name == "Ethereum Mainnet" and fresh.nativeCurrency.symbol == "ETH"
    assert fresh.wrapperNativeCurrency.contract.startswith("0x")
    assert fresh.rpc and "changed" not in fresh.faucets and fresh.ens["registry"]
    assert fresh.explorers[0].url.startswith("https://")


def test_non_builtin_integral_without_numpy():
    from numbers import Integral

    @Integral.register
    class ExternalInteger:
        def __int__(self):
            return 137

    assert get_chain_info(ExternalInteger()).chainId == 137
