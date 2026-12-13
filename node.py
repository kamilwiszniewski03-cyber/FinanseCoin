"""
FinanseCoin Network (FNC)
Prototyp edukacyjny blockchaina.
Nie jest gotowy do uruchomienia jako publiczna kryptowaluta.
"""

import hashlib
import json
import time
import os

from dataclasses import dataclass, asdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import RLock


# =====================================
# USTAWIENIA FINANSECOIN
# =====================================

COIN = "FNC"
NETWORK_NAME = "FinanseCoin Network"

MAX_SUPPLY = 1_000_000_000
CREATOR_RESERVE = 200_000_000
MINING_SUPPLY = 800_000_000

UNITS = 100_000_000

BLOCK_TIME_SECONDS = 60

# Około 4 lata przy blokach co minutę
HALVING_INTERVAL = 2_102_400

# Trudność demonstracyjna
DIFFICULTY = 4

# Początkowa nagroda w najmniejszych jednostkach
INITIAL_REWARD = (
    MINING_SUPPLY * UNITS
) // (HALVING_INTERVAL * 2)

MINING_LIMIT = MINING_SUPPLY * UNITS

CHAIN_FILE = "finansecoin_chain.json"


# =====================================
# FUNKCJE POMOCNICZE
# =====================================

def canonical_json(data):
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")


def format_coins(units):
    return units / UNITS


def calculate_hash(data):
    return hashlib.sha256(
        canonical_json(data)
    ).hexdigest()


# =====================================
# BLOK
# =====================================

@dataclass
class Block:

    height: int
    timestamp: int
    previous_hash: str
    miner: str
    reward_units: int
    nonce: int = 0
    hash: str = ""

    def hash_data(self):
        data = asdict(self)
        data.pop("hash")
        return data

    def calculate_hash(self):
        return calculate_hash(self.hash_data())

    def mine(self):

        target = "0" * DIFFICULTY

        while True:

            self.hash = self.calculate_hash()

            if self.hash.startswith(target):
                return

            self.nonce += 1

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        return cls(**data)


# =====================================
# GŁÓWNY WĘZEŁ FINANSECOIN
# =====================================

class FinanseCoinNode:

    def __init__(self):

        self.chain = []
        self.lock = RLock()

        self.load_chain()

    # ---------------------------------
    # BLOK GENESIS
    # ---------------------------------

    def create_genesis_block(self):

        block = Block(
            height=0,
            timestamp=0,
            previous_hash="0" * 64,
            miner="FinanseCoin",
            reward_units=0,
            nonce=0
        )

        block.hash = block.calculate_hash()

        return block

    # ---------------------------------
    # NAGRODA ZA KOPANIE
    # ---------------------------------

    def reward_for_height(self, height):

        if height <= 0:
            return 0

        halvings = (height - 1) // HALVING_INTERVAL

        if halvings >= 64:
            return 0

        return INITIAL_REWARD >> halvings

    # ---------------------------------
    # SUMA WYEMITOWANYCH MONET
    # ---------------------------------

    def mined_supply(self):

        return sum(
            block.reward_units
            for block in self.chain
        )

    # ---------------------------------
    # KOPANIE BLOKU
    # ---------------------------------

    def mine_block(self, miner):

        if not isinstance(miner, str):
            raise ValueError("Nieprawidłowy górnik")

        miner = miner.strip()

        if not miner or len(miner) > 128:
            raise ValueError("Nieprawidłowa nazwa górnika")

        with self.lock:

            height = len(self.chain)

            reward = self.reward_for_height(height)

            remaining = MINING_LIMIT - self.mined_supply()

            reward = min(reward, remaining)

            if reward <= 0:
                raise ValueError(
                    "Zakończono emisję monet przeznaczonych do kopania"
                )

            previous = self.chain[-1]

            block = Block(
                height=height,
                timestamp=max(
                    int(time.time()),
                    previous.timestamp + 1
                ),
                previous_hash=previous.hash,
                miner=miner,
                reward_units=reward
            )

            block.mine()

            self.chain.append(block)

            self.save_chain()

            return block

    # ---------------------------------
    # SPRAWDZANIE BLOCKCHAINA
    # ---------------------------------

    def validate_chain(self):

        if not self.chain:
            return False

        genesis = self.create_genesis_block()

        if self.chain[0].to_dict() != genesis.to_dict():
            return False

        total = 0

        target = "0" * DIFFICULTY

        for height, block in enumerate(self.chain):

            if block.height != height:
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

            expected = self.reward_for_height(height)

            remaining = MINING_LIMIT - total

            expected = min(expected, remaining)

            if block.reward_units != expected:
                return False

            total += block.reward_units

            if total > MINING_LIMIT:
                return False

        return total == self.mined_supply()

    # ---------------------------------
    # ZAPIS BLOCKCHAINA
    # ---------------------------------

    def save_chain(self):

        data = {
            "blocks": [
                block.to_dict()
                for block in self.chain
            ]
        }

        temporary_file = CHAIN_FILE + ".tmp"

        with open(
            temporary_file,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                data,
                file,
                indent=2
            )

        os.replace(
            temporary_file,
            CHAIN_FILE
        )

    # ---------------------------------
    # WCZYTYWANIE BLOCKCHAINA
    # ---------------------------------

    def load_chain(self):

        if not os.path.exists(CHAIN_FILE):

            self.chain = [
                self.create_genesis_block()
            ]

            self.save_chain()

            return

        try:

            with open(
                CHAIN_FILE,
                "r",
                encoding="utf-8"
            ) as file:

                data = json.load(file)

            self.chain = [
                Block.from_dict(item)
                for item in data["blocks"]
            ]

            if not self.validate_chain():
                raise ValueError("Niepoprawny blockchain")

        except Exception as error:

            raise RuntimeError(
                "Nie udało się wczytać blockchaina: "
                + str(error)
            )

    # ---------------------------------
    # INFORMACJE O SIECI
    # ---------------------------------

    def status(self):

        return {
            "name": "FinanseCoin",
            "symbol": COIN,
            "network": NETWORK_NAME,

            "blocks": len(self.chain),

            "mined_supply": format_coins(
                self.mined_supply()
            ),

            "max_supply": MAX_SUPPLY,

            "creator_reserve": CREATOR_RESERVE,

            "mining_supply": MINING_SUPPLY,

            "block_time_seconds": BLOCK_TIME_SECONDS,

            "halving_interval": HALVING_INTERVAL,

            "difficulty": DIFFICULTY,

            "valid": self.validate_chain()
        }


# =====================================
# URUCHOMIENIE WĘZŁA
# =====================================

node = FinanseCoinNode()


# =====================================
# API
# =====================================

class APIHandler(BaseHTTPRequestHandler):

    def send_json(self, data, status=200):

        body = json.dumps(
            data,
            indent=2
        ).encode("utf-8")

        self.send_response(status)

        self.send_header(
            "Content-Type",
            "application/json; charset=utf-8"
        )

        self.send_header(
            "Content-Length",
            str(len(body))
        )

        self.end_headers()

        self.wfile.write(body)

    # ---------------------------------
    # ZAPYTANIA GET
    # ---------------------------------

    def do_GET(self):

        if self.path == "/status":

            self.send_json(node.status())

        elif self.path == "/chain":

            self.send_json([
                block.to_dict()
                for block in node.chain
            ])

        else:

            self.send_json(
                {"error": "Nie znaleziono endpointu"},
                404
            )

    # ---------------------------------
    # ZAPYTANIA POST
    # ---------------------------------

    def do_POST(self):

        if self.path != "/mine":

            self.send_json(
                {"error": "Nie znaleziono endpointu"},
                404
            )

            return

        try:

            length = int(
                self.headers.get(
                    "Content-Length",
                    "0"
                )
            )

            if length <= 0 or length > 4096:

                self.send_json(
                    {"error": "Nieprawidłowy rozmiar danych"},
                    400
                )

                return

            data = json.loads(
                self.rfile.read(length)
            )

            block = node.mine_block(
                data.get("miner", "")
            )

            self.send_json(
                block.to_dict(),
                201
            )

        except (
            ValueError,
            json.JSONDecodeError
        ) as error:

            self.send_json(
                {"error": str(error)},
                400
            )

        except Exception:

            self.send_json(
                {"error": "Wystąpił błąd serwera"},
                500
            )

    def log_message(self, format, *args):
        return


# =====================================
# START
# =====================================

if __name__ == "__main__":

    print("================================")
    print(" FINANSECOIN NETWORK")
    print(" Symbol: FNC")
    print("================================")

    print("Liczba bloków:", len(node.chain))

    print(
        "Wykopane FNC:",
        node.status()["mined_supply"]
    )

    print("Blockchain poprawny:", node.validate_chain())

    print("API: http://127.0.0.1:8332")

    server = HTTPServer(
        ("127.0.0.1", 8332),
        APIHandler
    )

    print("Węzeł FinanseCoin uruchomiony.")

    try:
        server.serve_forever()

    except KeyboardInterrupt:
        print("Zatrzymywanie węzła...")

    finally:
        server.server_close()