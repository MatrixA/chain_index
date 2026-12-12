import json
from copy import deepcopy
from numbers import Integral
from pathlib import Path
from typing import Dict, List, Optional, Union

from pydantic import BaseModel, Field

from .exceptions import ChainNotFoundError, TokenNotFoundError

class NativeCurrency(BaseModel):
    name: str
    symbol: str
    decimals: int

class WrapperNativeCurrency(BaseModel):
    name: str
    symbol: str
    decimals: int
    contract: str

class Explorer(BaseModel):
    name: str
    url: str
    standard: Optional[str] = None

class TokenInfo(BaseModel):
    name: str
    symbol: str
    decimals: int
    contract: str
    chain_id: int
    price_usd: Optional[float] = None

class ChainInfo(BaseModel):
    name: str
    chain: Optional[str] = None
    chainId: int
    networkId: Optional[int] = None
    rpc: List[str] = Field(default_factory=list)
    faucets: List[str] = Field(default_factory=list)
    nativeCurrency: NativeCurrency
    wrapperNativeCurrency: Optional[WrapperNativeCurrency] = None
    infoURL: Optional[str] = None
    shortName: str
    icon: Optional[str] = None
    explorers: Optional[List[Explorer]] = None
    ens: Optional[dict] = None
    slip44: Optional[int] = None
    common_tokens: Optional[Dict[str, TokenInfo]] = None

class ChainTokens:
    """Container class for all tokens on a chain"""
    def __init__(self, chain_id: int):
        self.chain_id = chain_id
        self.chain = get_chain_info(chain_id)
        
        # Native token
        self.native_token = TokenInfo(
            name=self.chain.nativeCurrency.name,
            symbol=self.chain.nativeCurrency.symbol,
            decimals=self.chain.nativeCurrency.decimals,
            contract="0x0000000000000000000000000000000000000000",  # Native token uses zero address
            chain_id=chain_id,
            price_usd=0
        )
        
        # Wrapped native token if exists
        self.wrapped_native = None
        if self.chain.wrapperNativeCurrency:
            self.wrapped_native = TokenInfo(
                name=self.chain.wrapperNativeCurrency.name,
                symbol=self.chain.wrapperNativeCurrency.symbol,
                decimals=self.chain.wrapperNativeCurrency.decimals,
                contract=self.chain.wrapperNativeCurrency.contract,
                chain_id=chain_id,
                price_usd=0
            )
        
        # Common tokens
        self.common_tokens = get_chain_tokens(chain_id) if str(chain_id) in TOKENS else {}

    def get_all_tokens(self) -> Dict[str, TokenInfo]:
        """Get all tokens including native, wrapped native, and common tokens"""
        all_tokens = {self.native_token.symbol: self.native_token}
        if self.wrapped_native:
            all_tokens[self.wrapped_native.symbol] = self.wrapped_native
        all_tokens.update(self.common_tokens)
        return all_tokens

    def get_token(self, symbol: str) -> TokenInfo:
        """Match get_all_tokens() precedence without creating a merged dict."""
        symbol = symbol.upper()
        common = self.common_tokens.get(symbol)
        if common is not None:
            return common
        if self.wrapped_native and self.wrapped_native.symbol.upper() == symbol:
            return self.wrapped_native
        if self.native_token.symbol.upper() == symbol:
            return self.native_token
        raise TokenNotFoundError(f"Token {symbol} not found on chain {self.chain_id}")


def load_chains():
    json_path = Path(__file__).parent / 'data' / 'chains.json'
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_tokens():
    json_path = Path(__file__).parent / 'data' / 'common_tokens.json'
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def _build_indexes(chains):
    # The updater orders rows by source, mainnet first, then ID. Within a
    # field the first row wins. Later passes give names and aliases priority.
    by_id = {row["chainId"]: row for row in chains}
    by_text = {row["shortName"].lower(): row for row in reversed(chains)}
    for row in reversed(chains):
        by_text[row["name"].lower()] = row
    for row in reversed(chains):
        for alias in row.get("alias", ()):
            by_text[alias.lower()] = row
    return by_id, by_text


CHAINS = load_chains()
TOKENS = load_tokens()
_BY_ID, _BY_TEXT = _build_indexes(CHAINS)


def get_chain_info(chain_identifier: Union[int, str]) -> ChainInfo:
    """Look up a chain by integer ID, decimal/hex string, name or alias."""
    row = None
    if isinstance(chain_identifier, int):
        row = _BY_ID.get(chain_identifier)
    elif isinstance(chain_identifier, str):
        key = chain_identifier.lower()
        row = _BY_TEXT.get(key)
        if row is None:
            try:
                base = 16 if key.startswith(("0x", "-0x", "+0x")) else 10
                row = _BY_ID.get(int(key, base))
            except ValueError:
                pass
    elif isinstance(chain_identifier, Integral):
        row = _BY_ID.get(int(chain_identifier))

    if row is None:
        raise ChainNotFoundError(f"Chain not found: {chain_identifier}")
    info = ChainInfo(**row)
    # Pydantic 1 may return the original untyped dict from the snapshot.
    if info.ens is not None and info.ens is row["ens"]:
        info.ens = deepcopy(info.ens)
    return info


def get_token_info(chain_id: int, symbol: str) -> TokenInfo:
    """Get token information for a specific chain and symbol.
    
    Args:
        chain_id: The chain ID to look up
        symbol: The token symbol (e.g., 'USDT', 'USDC')
    
    Returns:
        TokenInfo object containing token details
    
    Raises:
        ChainNotFoundError: If the chain_id is not found
        TokenNotFoundError: If the token symbol is not found on the chain
    """
    chain_tokens = TOKENS.get(str(chain_id))
    if not chain_tokens:
        raise ChainNotFoundError(f"Chain ID {chain_id} not found in token database")
    
    token = chain_tokens.get(symbol.upper())
    if not token:
        raise TokenNotFoundError(f"Token {symbol} not found on chain {chain_id}")
    
    return TokenInfo(**token, chain_id=chain_id)

def get_chain_tokens(chain_id: int) -> Dict[str, TokenInfo]:
    """Get all common tokens for a specific chain.
    
    Args:
        chain_id: The chain ID to look up
    
    Returns:
        Dictionary of token symbols to TokenInfo objects
    
    Raises:
        ChainNotFoundError: If the chain_id is not found
    """
    chain_tokens = TOKENS.get(str(chain_id))
    if not chain_tokens:
        raise ChainNotFoundError(f"Chain ID {chain_id} not found in token database")
    
    return {
        symbol: TokenInfo(**token_data, chain_id=chain_id)
        for symbol, token_data in chain_tokens.items()
    }

def get_all_chain_tokens(chain_id: int) -> ChainTokens:
    """Get all tokens for a chain including native, wrapped native and common tokens.
    
    Args:
        chain_id: The chain ID to look up
    
    Returns:
        ChainTokens object containing all token information
    
    Raises:
        ChainNotFoundError: If the chain_id is not found
    """
    return ChainTokens(chain_id)
