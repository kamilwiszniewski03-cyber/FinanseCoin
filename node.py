#!/usr/bin/env python3
"""
FinanseCoin (FNC) — lokalny prototyp edukacyjny.

WAŻNE:
- To NIE jest gotowa, bezpieczna kryptowaluta ani fork Bitcoina.
- Brakuje m.in. podpisanych transakcji, portfeli, sieci P2P, konsensusu
  między wieloma węzłami, synchronizacji, ochrony przed atakami i audytu.
- API domyślnie nasłuchuje wyłącznie na 127.0.0.1 (lokalnie).
- Nie używaj tego kodu do przechowywania ani przesyłania prawdziwych pieniędzy.

Uruchomienie:
    python node.py

Sprawdzenie:
    http://127.0.0.1:8332/status
    http://127.0.0.1:8332/chain

Wydobycie bloku:
    POST http://127.0.0.1:8332/mine
    JSON: {"miner": "TwojaNazwa"}
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass, asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# PARAMETRY PROTOTYPU
# ---------------------------------------------------------------------------

COIN = "FNC"
PROJECT_NAME = "FinanseCoin"
NETWORK_NAME = "FinanseCoin Network"

DECIMALS = 8
UNITS_PER_COIN = 10 ** DECIMALS

MAX_SUPPLY = 1_000_000_000
CREATOR_RESERVE = 200_000_000
MINING_SUPPLY = MAX_SUPPLY - CREATOR_RESERVE

MAX_SUPPLY_UNITS = MAX_SUPPLY * UNITS_PER_COIN
MINING_SUPPLY_UNITS = MINING_SUPPLY * UNITS_PER_COIN

# Przybliżona emisja startowa. Łączna emisja kopalniana jest ograniczona
# twardym limitem 800 000 000 FNC.
INITIAL_REWARD_UNITS = 190_476_190_476
HALVING_INTERVAL = 210_000

TARGET_BLOCK_SECONDS = 60       # cel projektowy, nie egzekwowany przez prototyp
DIFFICULTY_ZEROES = 4           # demonstracyjna trudność PoW
API_HOST = "127.0.0.1"
API_PORT = 8332

DATA_DIR = Path(__file__).resolve().parent / "finansecoin_data"
CHAIN_FILE = DATA_DIR / "chain.json"

MAX_MINER_NAME_LENGTH = 64
MAX_REQUEST_BYTES = 4096


# ---------------------------------------------------------------------------
# FUNKCJE POMOCNICZE
# ---------------------------------------------------------------------------

def canonical_json(data: dict[str, Any]) -> str:
    """Stały format JSON, aby hash był zawsze obliczany tak samo."""
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def format_coins(units: int) -> str:
    whole, fraction = divmod(units, UNITS_PER_COIN)
    return f"{whole}.{fraction:0{DECIMALS}d}"


def reward_for_height(height: int, already_mined_units: int) -> int:
    """Nagroda za blok; nigdy nie przekroczy puli przeznaczonej na mining."""
    if height <= 0 or already_mined_units >= MINING_SUPPLY_UNITS:
        return 0

    halvings = (height - 1) // HALVING_INTERVAL
    if halvings >= 64:
        return 0

    reward = INITIAL_REWARD_UNITS >> halvings
    remaining = MINING_SUPPLY_UNITS - already_mined_units
    return max(0, min(reward, remaining))


# ---------------------------------------------------------------------------
# BLOK
# ---------------------------------------------------------------------------

@dataclass
class Block:
    height: int
    timestamp: int
    previous_hash: str
    miner: str
    reward_units: int
    nonce: int = 0
    hash: str = ""

    def payload(self) -> dict[str, Any]:
        return {
            "height": self.height,
            "timestamp": self.timestamp,
            "previous_hash": self.previous_hash,
            "miner": self.miner,
            "reward_units": self.reward_units,
            "nonce": self.nonce,
        }

    def calculate_hash(self) -> str:
        return sha256_hex(canonical_json(self.payload()))

    def mine(self, difficulty_zeroes: int) -> None:
        target = "0" * difficulty_zeroes
        while True:
            candidate = self.calculate_hash()
            if candidate.startswith(target):
                self.hash = candidate
                return
            self.nonce += 1

    def to_dict(self) -> dict[str, Any]:
        result = self.payload()
        result["hash"] = self.hash
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Block":
        required = {
            "height", "timestamp", "previous_hash", "miner",
            "reward_units", "nonce", "hash",
        }
        if not isinstance(data, dict) or set(data.keys()) != required:
            raise ValueError("Format bloku jest nieprawidłowy.")

        block = cls(
            height=data["height"],
            timestamp=data["timestamp"],
            previous_hash=data["previous_hash"],
            miner=data["miner"],
            reward_units=data["reward_units"],
            nonce=data["nonce"],
            hash=data["hash"],
        )
        return block


# ---------------------------------------------------------------------------
# ŁAŃCUCH
# ---------------------------------------------------------------------------

class FinanseCoinNode:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.chain: list[Block] = []
        self.load_chain()

    @staticmethod
    def create_genesis_block() -> Block:
        # Stały blok początkowy — identyczny dla każdego uruchomienia tej wersji.
        genesis = Block(
            height=0,
            timestamp=1_735_689_600,
            previous_hash="0" * 64,
            miner="FinanseCoin Genesis",
            reward_units=0,
            nonce=0,
        )
        genesis.mine(DIFFICULTY_ZEROES)
        return genesis

    def mined_supply(self) -> int:
        return sum(block.reward_units for block in self.chain)

    def create_block(self, miner: str) -> Block:
        if not isinstance(miner, str):
            raise ValueError("Nazwa górnika musi być tekstem.")

        miner = miner.strip()
        if not miner or len(miner) > MAX_MINER_NAME_LENGTH:
            raise ValueError(
                f"Nazwa górnika musi mieć od 1 do {MAX_MINER_NAME_LENGTH} znaków."
            )

        with self.lock:
            height = len(self.chain)
            previous = self.chain[-1]
            reward = reward_for_height(height, self.mined_supply())

            if reward <= 0:
                raise ValueError("Zakończono emisję monet przeznaczonych na mining.")

            block = Block(
                height=height,
                timestamp=max(int(time.time()), previous.timestamp + 1),
                previous_hash=previous.hash,
                miner=miner,
                reward_units=reward,
            )
            block.mine(DIFFICULTY_ZEROES)
            self.chain.append(block)

            try:
                self.save_chain()
            except Exception:
                self.chain.pop()
                raise

            return block

    def validate_chain(self) -> bool:
        with self.lock:
            if not self.chain:
                return False

            expected_genesis = self.create_genesis_block()
            if self.chain[0].to_dict() != expected_genesis.to_dict():
                return False

            total_mined = 0
            target = "0" * DIFFICULTY_ZEROES

            for height, block in enumerate(self.chain):
                if block.height != height:
                    return False
                if not isinstance(block.timestamp, int) or block.timestamp < 0:
                    return False
                if not isinstance(block.nonce, int) or block.nonce < 0:
                    return False
                if not isinstance(block.reward_units, int) or block.reward_units < 0:
                    return False
                if not isinstance(block.miner, str):
                    return False
                if not isinstance(block.previous_hash, str) or len(block.previous_hash) != 64:
                    return False
                if block.hash != block.calculate_hash():
                    return False
                if not block.hash.startswith(target):
                    return False

                if height == 0:
                    continue

                previous = self.chain[height - 1]
                if block.previous_hash != previous.hash:
                    return False
                if block.timestamp <= previous.timestamp:
                    return False

                expected_reward = reward_for_height(height, total_mined)
                if block.reward_units != expected_reward:
                    return False

                total_mined += block.reward_units
                if total_mined > MINING_SUPPLY_UNITS:
                    return False

            return total_mined == self.mined_supply()

    def save_chain(self) -> None:
        with self.lock:
            data = {"blocks": [block.to_dict() for block in self.chain]}
            temporary = CHAIN_FILE.with_suffix(".json.tmp")
            temporary.write_text(
                json.dumps(data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            os.replace(temporary, CHAIN_FILE)

    def load_chain(self) -> None:
        with self.lock:
            if not CHAIN_FILE.exists():
                self.chain = [self.create_genesis_block()]
                self.save_chain()
                return

            try:
                raw = json.loads(CHAIN_FILE.read_text(encoding="utf-8"))
                if not isinstance(raw, dict) or not isinstance(raw.get("blocks"), list):
                    raise ValueError("Nieprawidłowy plik łańcucha.")

                loaded = [Block.from_dict(item) for item in raw["blocks"]]
                self.chain = loaded

                if not self.validate_chain():
                    raise ValueError("Łańcuch nie przeszedł walidacji.")
            except Exception as error:
                raise RuntimeError(
                    f"Nie udało się bezpiecznie wczytać blockchaina: {error}. "
                    "Plik nie został automatycznie nadpisany."
                ) from error

    def status(self) -> dict[str, Any]:
        with self.lock:
            mined = self.mined_supply()
            return {
                "project": PROJECT_NAME,
                "symbol": COIN,
                "network": NETWORK_NAME,
                "blocks": len(self.chain),
                "last_height": len(self.chain) - 1,
                "mined_supply": format_coins(mined),
                "mining_limit": MINING_SUPPLY,
                "creator_reserve_planned": CREATOR_RESERVE,
                "max_supply_planned": MAX_SUPPLY,
                "decimals": DECIMALS,
                "target_block_seconds": TARGET_BLOCK_SECONDS,
                "halving_interval": HALVING_INTERVAL,
                "difficulty_zeroes": DIFFICULTY_ZEROES,
                "valid": self.validate_chain(),
                "mode": "local educational prototype; not production blockchain",
            }


# ---------------------------------------------------------------------------
# API HTTP
# ---------------------------------------------------------------------------

node = FinanseCoinNode()


class APIHandler(BaseHTTPRequestHandler):
    server_version = "FinanseCoinPrototype/0.1"

    def send_json(self, data: Any, status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/":
            self.send_json({
                "name": PROJECT_NAME,
                "symbol": COIN,
                "endpoints": ["/status", "/chain", "/block/0"],
                "note": "To jest lokalny prototyp edukacyjny.",
            })
            return

        if self.path == "/status":
            self.send_json(node.status())
            return

        if self.path == "/chain":
            with node.lock:
                self.send_json([block.to_dict() for block in node.chain])
            return

        if self.path.startswith("/block/"):
            try:
                height_text = self.path.rsplit("/", 1)[1]
                height = int(height_text)
                with node.lock:
                    if height < 0 or height >= len(node.chain):
                        self.send_json({"error": "Nie znaleziono bloku."}, 404)
                        return
                    self.send_json(node.chain[height].to_dict())
            except ValueError:
                self.send_json({"error": "Nieprawidłowy numer bloku."}, 400)
            return

        self.send_json({"error": "Nie znaleziono endpointu."}, 404)

    def do_POST(self) -> None:
        if self.path != "/mine":
            self.send_json({"error": "Nie znaleziono endpointu."}, 404)
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length <= 0 or content_length > MAX_REQUEST_BYTES:
                self.send_json({"error": "Nieprawidłowy rozmiar żądania."}, 400)
                return

            raw_body = self.rfile.read(content_length)
            data = json.loads(raw_body.decode("utf-8"))

            if not isinstance(data, dict):
                raise ValueError("Treść żądania musi być obiektem JSON.")

            block = node.create_block(data.get("miner", ""))
            self.send_json({
                "message": "Wykopano blok w lokalnym prototypie.",
                "block": block.to_dict(),
                "reward": format_coins(block.reward_units),
            }, 201)

        except (ValueError, json.JSONDecodeError) as error:
            self.send_json({"error": str(error)}, 400)
        except Exception as error:
            self.send_json({"error": f"Błąd serwera: {error}"}, 500)

    def log_message(self, fmt: str, *args: Any) -> None:
        # Standardowy log serwera, bez wypisywania danych żądań do użytkownika.
        print("[FinanseCoin API]", fmt % args)


# ---------------------------------------------------------------------------
# START
# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 54)
    print(" FINANSECOIN NETWORK — PROTOTYP LOKALNY")
    print(f" Symbol: {COIN}")
    print(f" Bloki: {len(node.chain)}")
    print(f" Wykopano: {format_coins(node.mined_supply())} FNC")
    print(f" Poprawność łańcucha: {node.validate_chain()}")
    print(f" API: http://{API_HOST}:{API_PORT}")
    print("=" * 54)
    print("Ten program nie jest gotową kryptowalutą produkcyjną.")

    server = ThreadingHTTPServer((API_HOST, API_PORT), APIHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nZatrzymywanie węzła FinanseCoin...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()