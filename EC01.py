"""Estudo de proporção de clientes lentos."""
from run import execute_study, scenario, scientific

# Cenários de heterogeneidade e parâmetros fixos
NUM_CLIENTS = 20
NUM_ROUNDS = 100
SLOW_CLIENT_PERCENTAGES = [0, 20, 40, 60]
NUM_HELPERS = 4
QUEUE_CAPACITY = 2
DATA_DISTRIBUTION = "IID"


def scenarios():
    fixed = scientific(NUM_CLIENTS=NUM_CLIENTS, NUM_ROUNDS=NUM_ROUNDS, NUM_HELPERS=NUM_HELPERS,
                       QUEUE_CAPACITY=QUEUE_CAPACITY, DATA_DISTRIBUTION=DATA_DISTRIBUTION)
    if not SLOW_CLIENT_PERCENTAGES:
        return []
    # Uma seleção comum evita trocar a identidade dos ajudantes entre cenários.
    most_slow = scenario(**dict(fixed, SLOW_CLIENT_PERCENTAGE=max(SLOW_CLIENT_PERCENTAGES)))
    return [scenario(**dict(fixed, SLOW_CLIENT_PERCENTAGE=p, HELPER_PARTITIONS=most_slow["HELPER_PARTITIONS"]))
            for p in SLOW_CLIENT_PERCENTAGES]


if __name__ == "__main__":
    execute_study("EC01", scenarios())

