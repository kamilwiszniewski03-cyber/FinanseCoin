"""
FINANSECOIN (FNC) — consensus prototype v2
Educational/testnet code only. NOT suitable for real funds or public mainnet.

Design:
- SHA-256 proof of work
- 1-minute target block interval (not yet used for difficulty adjustment)
- 210,000-block reward halving
- 800,000,000 FNC maximum mining emission
- 200,000,000 FNC creator allocation is NOT minted in this prototype;
  it must later be implemented transparently with an explicit vesting rule.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, asdict
from typing import Any

COIN = "FNC"
MAX_SUPPLY = 1_000_000_000
CREATOR_RESERVE = 200_000_000
MINING_SUPPLY = 800_000_000

UNITS = 100_000_000
BLOCK_TIME_SECONDS = 60
HALVING_INTERVAL = 210_000
DIFFICULTY = 4

# 800,000,000 FNC / (210,000 * (1 + 1/2 + 1/4 + ...))
# = 800,000,000 / 420,000 FNC per first-era block.
INITIAL_REWARD_UNITS = (MINING_SUPPLY * UNITS) // (2 * HALVING_INTERVAL)
MINING_LIMIT_UNITS = MINING_SUPPLY * UNITS


def canonical_json(value: Any) -> bytes:
    """Stable serialization so the same data always produces the same hash."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


@dataclass
class Block:
    height: int
    timestamp: int
    transactions: list[dict[str, Any]]
    previous_hash: str
    nonce: int = 0
    hash: str = ""

    def header_data(self) -> dict[str, Any]:
        return {
            "height": self.height,
            "timestamp": self.timestamp,
            "transactions": self.transactions,
            "previous_hash": self.previous_hash,
            "nonce": self.nonce,
        }

    def calculate_hash(self) -> str:
        return hashlib.sha256(canonical_json(self.header_data())).hexdigest()

    def mine(self, difficulty: int) -> None:
        target = "0" * difficulty
        while True:
            self.hash = self.calculate_hash()
            if self.hash.startswith(target):
                return
            self.nonce += 1


class FinanseCoin:
    def __init__(self) -> None:
        self.chain: list[Block] = []
        self.mined_supply_units = 0
        self._create_genesis_block()

    def _create_genesis_block(self) -> None:
        genesis = Block(
            height=0,
            timestamp=1_767_225_600,  # fixed test genesis timestamp
            transactions=[{"type": "genesis", "message": "FinanseCoin Network"}],
            previous_hash="0" * 64,
        )
        genesis.hash = genesis.calculate_hash()
        self.chain.append(genesis)

    def get_block_reward_units(self, next_height: int) -> int:
        halvings = next_height // HALVING_INTERVAL
        if halvings >= 64:
            return 0
        return INITIAL_REWARD_UNITS >> halvings

    def mine_block(self, miner_address: str) -> bool:
        if not miner_address or not miner_address.strip():
            raise ValueError("Adres górnika nie może być pusty.")

        next_height = len(self.chain)
        reward = self.get_block_reward_units(next_height)
        remaining = MINING_LIMIT_UNITS - self.mined_supply_units
        reward = min(reward, remaining)

        if reward <= 0:
            print("Osiągnięto limit emisji z wydobycia.")
            return False

        tx = [{
            "type": "coinbase",
            "miner": miner_address.strip(),
            "amount_units": reward,
            "currency": COIN,
        }]

        block = Block(
            height=next_height,
            timestamp=max(int(time.time()), self.chain[-1].timestamp + 1),
            transactions=tx,
            previous_hash=self.chain[-1].hash,
        )
        block.mine(DIFFICULTY)

        # Only update the issued supply after the block has been mined.
        self.chain.append(block)
        self.mined_supply_units += reward

        print(
            f"Blok {block.height} | hash={block.hash} | "
            f"nagroda={reward / UNITS:.8f} {COIN}"
        )
        return True

    def validate_chain(self) -> bool:
        if not self.chain:
            return False

        genesis = self.chain[0]
        if genesis.height != 0 or genesis.previous_hash != "0" * 64:
            return False
        if genesis.hash != genesis.calculate_hash():
            return False

        calculated_supply = 0

        for i in range(1, len(self.chain)):
            block = self.chain[i]
            previous = self.chain[i - 1]

            if block.height != i:
                return False
            if block.previous_hash != previous.hash:
                return False
            if block.timestamp <= previous.timestamp:
                return False
            if block.hash != block.calculate_hash():
                return False
            if not block.hash.startswith("0" * DIFFICULTY):
                return False

            # This prototype permits exactly one coinbase transaction per block.
            if len(block.transactions) != 1:
                return False
            tx = block.transactions[0]
            if tx.get("type") != "coinbase" or tx.get("currency") != COIN:
                return False
            if not isinstance(tx.get("amount_units"), int) or tx["amount_units"] <= 0:
                return False
            if not isinstance(tx.get("miner"), str) or not tx["miner"].strip():
                return False

            expected = self.get_block_reward_units(block.height)
            expected = min(expected, MINING_LIMIT_UNITS - calculated_supply)
            if tx["amount_units"] != expected:
                return False

            calculated_supply += tx["amount_units"]
            if calculated_supply > MINING_LIMIT_UNITS:
                return False

        return calculated_supply == self.mined_supply_units

    def show_status(self) -> None:
        mined = self.mined_supply_units / UNITS
        print("\n===== FINANSECOIN — TESTNET PROTOTYPE v2 =====")
        print(f"Nazwa: FinanseCoin")
        print(f"Symbol: {COIN}")
        print(f"Wysokość łańcucha: {len(self.chain) - 1}")
        print(f"Wydobyto: {mined:,.8f} {COIN}")
        print(f"Limit wydobycia: {MINING_SUPPLY:,.0f} {COIN}")
        print(f"Planowana rezerwa twórcy: {CREATOR_RESERVE:,.0f} {COIN} (jeszcze nieutworzona)")
        print(f"Maksymalna planowana podaż: {MAX_SUPPLY:,.0f} {COIN}")
        print(f"Poprawność łańcucha: {self.validate_chain()}")


if __name__ == "__main__":
    node = FinanseCoin()
    node.mine_block("TEST_ADDRESS_1")
    node.mine_block("TEST_ADDRESS_2")
    node.mine_block("TEST_ADDRESS_3")
    node.show_status()

