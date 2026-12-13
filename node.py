"""
FinanseCoin Network (FNC)
Pierwszy moduł węzła blockchain.
Wersja rozwojowa — nie jest jeszcze gotowa na publiczną sieć.
"""

import hashlib
import json
import time
from dataclasses import dataclass, asdict
from http.server import BaseHTTPRequestHandler, HTTPServer

COIN = "FNC"
MAX_SUPPLY = 1_000_000_000
CREATOR_RESERVE = 200_000_000
MINING_SUPPLY = 800_000_000

UNITS = 100_000_000
BLOCK_TIME_SECONDS = 60
HALVING_INTERVAL = 210_000
DIFFICULTY = 4

INITIAL_REWARD = (
    MINING_SUPPLY * UNITS
) // (HALVING_INTERVAL * 2)

MINING_LIMIT = MINING_SUPPLY * UNITS
CHAIN_FILE = "finansecoin_chain.json"


def canonical_json(data):
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")


@dataclass
class Block:
    height: int
    timestamp: int
    previous_hash: str
    miner: str
    reward_units: int
    nonce: int = 0
    hash: str = ""

    def calculate_hash(self):
        data = asdict(self)
        data.pop("hash")
        return hashlib.sha256(
            canonical_json(data)
        ).hexdigest()

    def mine(self):
        target = "0" * DIFFICULTY

        while True:
            self.hash = self.calculate_hash()

            if self.hash.startswith(target):
                return

            self.nonce += 1


class FinanseCoinNode:

    def __init__(self):
        self.chain = []
        self.mined_supply = 0

        self.load_chain()

        if not self.chain:
            self.create_genesis()

    def create_genesis(self):
        genesis = Block(
            height=0,
            timestamp=0,
            previous_hash="0" * 64,
            miner="GENESIS",
            reward_units=0
        )

        genesis.hash = genesis.calculate_hash()
        self.chain.append(genesis)
        self.save_chain()

    def reward_for_height(self, height):
        halvings = height // HALVING_INTERVAL

        if halvings >= 64:
            return 0

        return INITIAL_REWARD >> halvings

    def mine_block(self, miner):
        if not miner or len(miner) > 128:
            raise ValueError("Nieprawidłowy identyfikator górnika")

        height = len(self.chain)
        reward = self.reward_for_height(height)

        remaining = MINING_LIMIT - self.mined_supply
        reward = min(reward, remaining)

        if reward <= 0:
            raise ValueError("Limit emisji został osiągnięty")

        block = Block(
            height=height,
            timestamp=max(
                int(time.time()),
                self.chain[-1].timestamp + 1
            ),
            previous_hash=self.chain[-1].hash,
            miner=miner,
            reward_units=reward
        )

        block.mine()

        self.chain.append(block)
        self.mined_supply += reward

        self.save_chain()

        return block

    def validate_chain(self):
        total = 0

        for height, block in enumerate(self.chain):
            if block.height != height:
                return False

            if block.hash != block.calculate_hash():
                return False

            if height == 0:
                if block.previous_hash != "0" * 64:
                    return False
                continue

            previous = self.chain[height - 1]

            if block.previous_hash != previous.hash:
                return False

            if block.timestamp <= previous.timestamp:
                return False

            if not block.hash.startswith("0" * DIFFICULTY):
                return False

            expected = min(
                self.reward_for_height(height),
                MINING_LIMIT - total
            )

            if block.reward_units != expected:
                return False

            total += block.reward_units

        return total == self.mined_supply

    def save_chain(self):
        data = {
            "mined_supply": self.mined_supply,
            "chain": [asdict(b) for b in self.chain]
        }

        with open(CHAIN_FILE, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2)

    def load_chain(self):
        try:
            with open(CHAIN_FILE, "r", encoding="utf-8") as file:
                data = json.load(file)

            self.chain = [
                Block(**item) for item in data["chain"]
            ]

            self.mined_supply = data["mined_supply"]

            if not self.validate_chain():
                raise ValueError("Niepoprawny blockchain")

        except FileNotFoundError:
            self.chain = []
            self.mined_supply = 0

    def status(self):
        return {
            "name": "FinanseCoin",
            "symbol": COIN,
            "network": "FinanseCoin Network",
            "blocks": len(self.chain),
            "mined_supply": self.mined_supply / UNITS,
            "max_supply": MAX_SUPPLY,
            "creator_reserve": CREATOR_RESERVE,
            "difficulty": DIFFICULTY,
            "valid": self.validate_chain()
        }


node = FinanseCoinNode()


class APIHandler(BaseHTTPRequestHandler):

    def send_json(self, data, status=200):
        body = json.dumps(data, indent=2).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/status":
            self.send_json(node.status())

        elif self.path == "/chain":
            self.send_json([
                asdict(block) for block in node.chain
            ])

        else:
            self.send_json({"error": "Nie znaleziono endpointu"}, 404)

    def do_POST(self):
        if self.path != "/mine":
            self.send_json({"error": "Nie znaleziono endpointu"}, 404)
            return

        try:
            length = int(self.headers.get("Content-Length", 0))

            if length > 4096:
                self.send_json({"error": "Dane są za duże"}, 413)
                return

            data = json.loads(self.rfile.read(length))
            block = node.mine_block(data.get("miner", ""))

            self.send_json(asdict(block), 201)

        except (ValueError, json.JSONDecodeError) as error:
            self.send_json({"error": str(error)}, 400)


if __name__ == "__main__":
    print("FinanseCoin Node uruchomiony")
    print("API: http://127.0.0.1:8332")
    HTTPServer(("127.0.0.1", 8332), APIHandler).serve_forever()