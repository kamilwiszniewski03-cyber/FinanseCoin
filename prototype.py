import hashlib
import json
import time

# FINANSECOIN (FNC) — PROTOTYP TESTOWY

COIN = "FNC"
MAX_SUPPLY = 1_000_000_000

# Planowana dystrybucja
CREATOR_RESERVE = 200_000_000
MINING_SUPPLY = 800_000_000

# Parametry testowe
BLOCK_TIME_SECONDS = 60
HALVING_INTERVAL = 210_000
DIFFICULTY = 4

# Najmniejsza jednostka FNC = 0.00000001 FNC
UNITS = 100_000_000

INITIAL_REWARD = 190_476_190_476
MINING_LIMIT = MINING_SUPPLY * UNITS


class Block:
    def __init__(self, index, transactions, previous_hash):
        self.index = index
        self.timestamp = time.time()
        self.transactions = transactions
        self.previous_hash = previous_hash
        self.nonce = 0
        self.hash = self.calculate_hash()

    def calculate_hash(self):
        block_data = {
            "index": self.index,
            "timestamp": self.timestamp,
            "transactions": self.transactions,
            "previous_hash": self.previous_hash,
            "nonce": self.nonce
        }

        encoded = json.dumps(
            block_data,
            sort_keys=True
        ).encode()

        return hashlib.sha256(encoded).hexdigest()

    def mine(self, difficulty):
        target = "0" * difficulty

        while not self.hash.startswith(target):
            self.nonce += 1
            self.hash = self.calculate_hash()

        print("Wydobyto blok:", self.index)
        print("Hash:", self.hash)


class FinanseCoin:
    def __init__(self):
        self.chain = []
        self.mined_supply = 0

        genesis = Block(
            0,
            [{"message": "FinanseCoin Network Genesis"}],
            "0"
        )

        self.chain.append(genesis)

    def get_reward(self):
        halvings = len(self.chain) // HALVING_INTERVAL

        if halvings >= 64:
            return 0

        return INITIAL_REWARD >> halvings

    def mine_block(self, miner_address):
        reward = self.get_reward()

        remaining = MINING_LIMIT - self.mined_supply
        reward = min(reward, remaining)

        if reward <= 0:
            print("Osiągnięto limit wydobycia.")
            return

        transactions = [{
            "type": "mining_reward",
            "miner": miner_address,
            "amount_units": reward,
            "currency": COIN
        }]

        previous_hash = self.chain[-1].hash

        block = Block(
            len(self.chain),
            transactions,
            previous_hash
        )

        block.mine(DIFFICULTY)

        self.chain.append(block)
        self.mined_supply += reward

        print(
            "Nagroda:",
            reward / UNITS,
            COIN
        )

    def validate_chain(self):
        for i in range(1, len(self.chain)):
            current = self.chain[i]
            previous = self.chain[i - 1]

            if current.previous_hash != previous.hash:
                return False

            if current.hash != current.calculate_hash():
                return False

            if not current.hash.startswith("0" * DIFFICULTY):
                return False

        return True

    def show_status(self):
        print("\n===== FINANSECOIN =====")
        print("Nazwa:", "FinanseCoin")
        print("Symbol:", COIN)
        print("Bloki:", len(self.chain))
        print("Wydobyto:", self.mined_supply / UNITS, COIN)
        print("Maksymalna podaż:", MAX_SUPPLY, COIN)
        print("Rezerwa twórcy:", CREATOR_RESERVE, COIN)
        print("Poprawność blockchaina:", self.validate_chain())


if __name__ == "__main__":
    network = FinanseCoin()

    network.mine_block("TESTOWY_PORTFEL_1")
    network.mine_block("TESTOWY_PORTFEL_2")
    network.mine_block("TESTOWY_PORTFEL_3")

    network.show_status()