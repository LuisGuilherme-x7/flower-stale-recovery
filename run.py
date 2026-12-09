"""Executa um cenário semissíncrono e salva seus resultados."""
import argparse
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import json
from math import isfinite
import os
from pathlib import Path
from random import Random
from pytorchexample.dataset_config import DATASETS as datasets

# Configuração do teste inicial
NUM_CLIENTS = 6
NUM_ROUNDS = 10
EVALUATION_INTERVAL = 10  # Avalia tamb?m v0 e a vers?o final.
LOCAL_EPOCHS = 1
BATCH_SIZE = 32
SEED = 101

# Heterogeneidade e versões
SLOW_CLIENT_PERCENTAGE = 33.33
SLOW_FACTOR = 4.0
AGGREGATION_SIZE = 2
MAX_STALENESS = 1

# Recuperação proximal e janela Recent
ENABLE_RECOVERY = True
NUM_HELPERS = 2
QUEUE_CAPACITY = 2
RECOVERY_STEPS = 20
MAX_RECOVERY_ATTEMPTS = 2
RECOVERY_LR = 0.01
RECOVERY_MOMENTUM = 0.0
PROXIMAL_MU = 0.5
RECENT_WINDOW = 1

# Treinamento adaptativo
ENABLE_FEDQS = False
LEARNING_RATE = 0.01
MOMENTUM = 0.0
INITIAL_LR = 0.1
MIN_LR = 0.001
MAX_LR = 0.2
LR_CHANGE_RATE = 0.002
INITIAL_MOMENTUM = 0.1
MOMENTUM_CHANGE_RATE = 0.2
MAX_MOMENTUM = 0.9
GRADIENT_CLIP = 20.0

# Dados e recursos da simulação
DATASET = "CIFAR10"  # Alternativa: "FashionMNIST".
DATA_DISTRIBUTION = "IID"
DIRICHLET_ALPHA = 0.5
RAY_CPUS = 4
PROGRESS_TIMEOUT = 180
MAX_BATCHES = 0  # Zero executa a época completa. --max-batches limita apenas o teste.

METRICS = {
    "accuracy": True,
    "loss": True,
    "computational_work": True,
    "communication": True,
    "staleness": True,
    "throughput": True,
    "drop": True,
    "queue_utilization": True,
    "mrt": True,
}
DEFAULTS = {key: value for key, value in list(globals().items()) if key.isupper()}
ROOT = Path(__file__).resolve().parent


def scenario(label=None, **overrides):
    cfg = dict(DEFAULTS, **overrides)
    if cfg["DATASET"] not in datasets:
        raise ValueError("DATASET deve ser CIFAR10 ou FashionMNIST.")
    count = cfg["NUM_CLIENTS"]
    percentage = cfg["SLOW_CLIENT_PERCENTAGE"]
    if not (type(count) is int and 2 <= count and 0 <= percentage <= 100):
        raise ValueError("Quantidade de clientes ou percentual inválido.")
    slow_count = int((Decimal(str(percentage)) * count / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    for key in ("NUM_ROUNDS", "LOCAL_EPOCHS", "BATCH_SIZE", "RECOVERY_STEPS", "MAX_RECOVERY_ATTEMPTS",
                "RAY_CPUS", "PROGRESS_TIMEOUT", "EVALUATION_INTERVAL"):
        if type(cfg[key]) is not int or cfg[key] < 1:
            raise ValueError(f"{key} deve ser inteiro positivo.")
    for key in ("SEED", "QUEUE_CAPACITY", "MAX_STALENESS", "RECENT_WINDOW", "MAX_BATCHES", "NUM_HELPERS"):
        if type(cfg[key]) is not int or cfg[key] < 0:
            raise ValueError(f"{key} deve ser inteiro não negativo.")
    if not 2 <= cfg["AGGREGATION_SIZE"] <= count or type(cfg["AGGREGATION_SIZE"]) is not int:
        raise ValueError("AGGREGATION_SIZE deve ser inteiro entre dois e o total de clientes.")
    if not isfinite(cfg["SLOW_FACTOR"]) or cfg["SLOW_FACTOR"] < 1:
        raise ValueError("SLOW_FACTOR deve ser finito e no mínimo 1.")
    if cfg["DATA_DISTRIBUTION"] not in {"IID", "Non-IID"} or not 0 < cfg["DIRICHLET_ALPHA"] < float("inf"):
        raise ValueError("Use distribuição IID ou Non-IID e um alfa finito positivo.")
    if not 0 < cfg["MIN_LR"] <= cfg["INITIAL_LR"] <= cfg["MAX_LR"] < float("inf"):
        raise ValueError("Limites de taxa de aprendizado inválidos.")
    if not 0 < cfg["LEARNING_RATE"] < float("inf") or not 0 <= cfg["MOMENTUM"] < 1 or not 0 <= cfg["RECOVERY_MOMENTUM"] < 1:
        raise ValueError("Invalid fixed SGD settings.")
    if not 0 <= cfg["INITIAL_MOMENTUM"] <= cfg["MAX_MOMENTUM"] < 1:
        raise ValueError("Limites de momentum inválidos.")
    for key in ("GRADIENT_CLIP", "RECOVERY_LR", "PROXIMAL_MU", "LR_CHANGE_RATE", "MOMENTUM_CHANGE_RATE"):
        if not isfinite(cfg[key]) or cfg[key] < 0 or (key in {"GRADIENT_CLIP", "RECOVERY_LR"} and cfg[key] == 0):
            raise ValueError(f"{key} fora do intervalo válido.")
    if set(cfg["METRICS"]) != set(METRICS) or any(type(value) is not bool for value in cfg["METRICS"].values()):
        raise ValueError("Informe um booleano para cada uma das nove métricas.")
    helper_count = cfg["NUM_HELPERS"] if cfg["ENABLE_RECOVERY"] else 0
    if cfg["ENABLE_RECOVERY"] and not 1 <= helper_count <= count - slow_count:
        raise ValueError("Quantidade insuficiente de clientes rápidos para os ajudantes solicitados.")
    order = list(range(count))
    Random(cfg["SEED"]).shuffle(order)
    slow = sorted(order[:slow_count])
    fast = set(order) - set(slow)
    helpers = sorted(cfg.get("HELPER_PARTITIONS", sorted(fast)[:helper_count]))
    if len(set(helpers)) != helper_count or len(helpers) != helper_count or not set(helpers) <= fast:
        raise ValueError("As partições dos ajudantes devem ser distintas e pertencer aos clientes rápidos.")
    effective = 100 * slow_count / count
    if label is None:
        label = f"{percentage:g}% de clientes lentos"
        if abs(percentage - effective) > 1e-4:
            label += f" ({slow_count}/{count}, {effective:.4g}% efetivos)"
    return dict(cfg, label=label, SLOW_PARTITIONS=slow, HELPER_PARTITIONS=helpers,
                EFFECTIVE_SLOW_PERCENTAGE=effective)


def scientific(**overrides):
    fixed = dict(NUM_CLIENTS=20, NUM_ROUNDS=100, SLOW_CLIENT_PERCENTAGE=40, INITIAL_LR=0.01,
                 NUM_HELPERS=4, MAX_BATCHES=0)
    return dict(fixed, **overrides)


def configure_data_cache():
    cache = ROOT / ".cache" / "datasets"
    os.environ.setdefault("HF_DATASETS_CACHE", str(cache))
    os.environ.setdefault("HF_HUB_CACHE", str(cache.parent / "hub"))


def execute_study(study, scenarios, *, metric_charts=True):
    import sys

    configure_data_cache()
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    if sys.platform == "win32":
        # Ray 2.55 pode cair ao abrir o log de eventos no Windows.
        os.environ.setdefault("RAY_event_log_reporter_enabled", "0")
        os.environ.setdefault("RAY_TMPDIR", str(ROOT / ".ray"))
    import ray
    from flwr.serverapp import ServerApp
    from flwr.simulation import run_simulation

    from pytorchexample.client_app import app as client
    from pytorchexample.metrics import export
    from pytorchexample.server_app import execute

    if not scenarios or len({cfg["label"] for cfg in scenarios}) != len(scenarios):
        raise ValueError("Informe ao menos um cenário e use rótulos distintos.")
    if any(cfg["METRICS"] != scenarios[0]["METRICS"] for cfg in scenarios):
        raise ValueError("Cenários comparados devem usar a mesma seleção de métricas.")
    output = ROOT / "Resultados" / study / datetime.now().strftime("Execucao_%Y-%m-%d_%H-%M-%S_%f")
    output.mkdir(parents=True)
    (output / "config.json").write_text(json.dumps(scenarios, indent=2, ensure_ascii=False), encoding="utf-8")
    results = []
    for cfg in scenarios:
        server = ServerApp()
        result = []

        @server.main()
        def run_server(grid, context):
            result.append(execute(grid, cfg))

        print(f"{study} | {cfg['label']} | lentos {cfg['SLOW_PARTITIONS']} | ajudantes {cfg['HELPER_PARTITIONS']}",
              flush=True)
        try:
            run_simulation(server, client, cfg["NUM_CLIENTS"], backend_config={
                "init_args": {"num_cpus": cfg["RAY_CPUS"], "num_gpus": 0, "include_dashboard": False},
                "client_resources": {"num_cpus": 1, "num_gpus": 0},
            })
        finally:
            ray.shutdown()
        if len(result) != 1 or result[0].global_rows[-1]["agregacao"] != cfg["NUM_ROUNDS"]:
            raise RuntimeError(f"Execução incompleta. Configuração registrada em {output}")
        results.append((cfg, result[0]))
    export(output, results, metric_charts=metric_charts)
    print(f"Resultados em {output}", flush=True)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=datasets, default=DATASET)
    parser.add_argument("--max-batches", type=int, default=MAX_BATCHES,
                        help="Limite de batches apenas do treino normal no teste.")
    args = parser.parse_args()
    study = "Testes" if args.dataset == "CIFAR10" else "Testes_FashionMNIST"
    execute_study(study, [scenario(DATASET=args.dataset, MAX_BATCHES=args.max_batches)])


