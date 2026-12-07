"""Estudo de capacidade de espera para recuperação."""
from run import execute_study, scenario, scientific

# Capacidade da fila e parâmetros fixos
NUM_CLIENTS = 20
NUM_ROUNDS = 100
SLOW_CLIENT_PERCENTAGE = 40
NUM_HELPERS = 2
QUEUE_VALUES = [0, 2, 4, 8]
DATA_DISTRIBUTION = "IID"


def scenarios():
    fixed = scientific(NUM_CLIENTS=NUM_CLIENTS, NUM_ROUNDS=NUM_ROUNDS, NUM_HELPERS=NUM_HELPERS,
                       SLOW_CLIENT_PERCENTAGE=SLOW_CLIENT_PERCENTAGE, DATA_DISTRIBUTION=DATA_DISTRIBUTION)
    return [scenario("1 vaga na fila" if n == 1 else f"{n} vagas na fila", **dict(fixed, QUEUE_CAPACITY=n))
            for n in QUEUE_VALUES]


if __name__ == "__main__":
    execute_study("EC03", scenarios())
