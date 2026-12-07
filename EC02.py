"""Estudo de disponibilidade de ajudantes."""
from run import execute_study, scenario, scientific

# Quantidade de ajudantes e parâmetros fixos
NUM_CLIENTS = 20
NUM_ROUNDS = 100
SLOW_CLIENT_PERCENTAGE = 40
HELPER_VALUES = [1, 2, 4, 6]
QUEUE_CAPACITY = 2
DATA_DISTRIBUTION = "IID"


def scenarios():
    fixed = scientific(NUM_CLIENTS=NUM_CLIENTS, NUM_ROUNDS=NUM_ROUNDS, QUEUE_CAPACITY=QUEUE_CAPACITY,
                       SLOW_CLIENT_PERCENTAGE=SLOW_CLIENT_PERCENTAGE, DATA_DISTRIBUTION=DATA_DISTRIBUTION)
    return [scenario("1 ajudante" if n == 1 else f"{n} ajudantes", **dict(fixed, NUM_HELPERS=n))
            for n in HELPER_VALUES]


if __name__ == "__main__":
    execute_study("EC02", scenarios())
