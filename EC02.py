"""Quantidade de ajudantes."""
from estudos_a07 import matrix, run_study

# ==========================================
# CONFIGURA??O GERAL
# ==========================================
DATASET = "FashionMNIST"  # Alternativa: "CIFAR10".
NUM_CLIENTS = 20
# 10: teste operacional. 30: teste rápido. 50: configuração científica.
NUM_ROUNDS = 50
LOCAL_EPOCHS = 1
BATCH_SIZE = 32
SEEDS = [202]
# SEEDS = [202, 303, 404]  # Campanha definitiva.

# Treinamento e dados
LEARNING_RATE = 0.01
MOMENTUM = 0.9
RECOVERY_MOMENTUM = 0.0
ENABLE_FEDQS = False
GRADIENT_CLIP = 20.0
DATA_DISTRIBUTION = "Non-IID"
DIRICHLET_ALPHA = 0.5

# Agrega??o, heterogeneidade e recupera??o
AGGREGATION_SIZE = 4
MAX_STALENESS = 1
EVALUATION_INTERVAL = 10
SLOW_FACTOR = 4.0
RECOVERY_STEPS = 20
MAX_RECOVERY_ATTEMPTS = 2
RECOVERY_LR = 0.01
PROXIMAL_MU = 0.5
RECENT_WINDOW = 1
RAY_CPUS = 4
MAX_BATCHES = 0

# Controle da execu??o
REUSE_VALID_RESULTS = True
RESUME_INTERRUPTED = True
GENERATE_TIMELINE = True
ONLY_PLOT = False
RESULTS_TO_PLOT = None  # Caminho da pasta Execucao_... em modo ONLY_PLOT.

# ==========================================
# GR?FICOS (os CSVs s?o sempre coletados)
# ==========================================
PLOT_ACCURACY = True
PLOT_ACCURACY_TIME = True
PLOT_ACCURACY_WORK = True
PLOT_LOSS = False
PLOT_COMPUTATIONAL_WORK = True
PLOT_WASTED_WORK = True
PLOT_COMMUNICATION = False
PLOT_STALENESS = False
PLOT_THROUGHPUT = True
PLOT_ROUND_RATE = False
PLOT_ROUND_TIME = False
PLOT_DROP = True
PLOT_QUEUE_UTILIZATION = True
PLOT_QUEUE_WAITING_TIME = True
PLOT_MRT = True
PLOT_EFFECTIVE_RECOVERIES = True
PLOT_PARTICIPATION = False
PLOT_AGGREGATION_BUFFER = False
PLOT_TIMELINE = True

# Funcionamento interno da recuperação
PLOT_RECOVERY_EFFECTIVENESS = True
PLOT_RECOVERY_FLOW = True
PLOT_RECOVERY_SIMILARITY = True
PLOT_RECOVERY_TIMELINE = True

# Quantidade de ajudantes e par?metros fixos
HELPER_VALUES = [1, 2, 4, 6]
SLOW_CLIENT_PERCENTAGE = 30
QUEUE_CAPACITY = 2
POLICIES = ["Recover"]

def scenarios():
    """Resolve todos os par?metros e sementes sem iniciar treinamento."""
    return matrix("EC02", globals())


def main():
    run_study("EC02", globals())


if __name__ == "__main__":
    main()
