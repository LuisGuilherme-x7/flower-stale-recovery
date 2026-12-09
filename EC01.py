"""Percentual de clientes lentos."""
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
ONLY_PLOT = True
RESULTS_TO_PLOT = None  # Usa a execução válida mais recente do dataset selecionado.

# ==========================================
# GR?FICOS (os CSVs s?o sempre coletados)
# ==========================================
PLOT_FINAL_ACCURACY = True
PLOT_ACCURACY_GAIN = True
PLOT_WASTE_REDUCTION = True
PLOT_ACCURACY = False
PLOT_ACCURACY_TIME = False
PLOT_ACCURACY_WORK = False
PLOT_LOSS = False
PLOT_COMPUTATIONAL_WORK = True
PLOT_WASTED_WORK = True
PLOT_COMMUNICATION = False
PLOT_STALENESS = False
PLOT_THROUGHPUT = True
PLOT_ROUND_RATE = False
PLOT_ROUND_TIME = False
PLOT_DROP = True
PLOT_QUEUE_UTILIZATION = False
PLOT_QUEUE_WAITING_TIME = False
PLOT_MRT = True
PLOT_EFFECTIVE_RECOVERIES = True
PLOT_PARTICIPATION = False
PLOT_AGGREGATION_BUFFER = False
PLOT_TIMELINE = True

# Funcionamento interno da recuperação
PLOT_RECOVERY_EFFECTIVENESS = False
PLOT_RECOVERY_FLOW = False
PLOT_RECOVERY_SIMILARITY = True
PLOT_RECOVERY_TIMELINE = True

# Percentuais de clientes lentos e par?metros fixos
SLOW_CLIENT_PERCENTAGES = [5, 25, 45, 65]
NUM_HELPERS = 2
QUEUE_CAPACITY = 2
POLICIES = ["Discard", "Recover"]

def scenarios():
    """Resolve todos os par?metros e sementes sem iniciar treinamento."""
    return matrix("EC01", globals())


def main():
    if ONLY_PLOT:
        from graficos_ec01 import replot_latest
        replot_latest(DATASET, RESULTS_TO_PLOT, globals())
    else:
        run_study("EC01", globals())


if __name__ == "__main__":
    main()
