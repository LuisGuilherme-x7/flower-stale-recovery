"""Treinamento normal e recuperação em ClientApps Flower."""
from math import ceil
from time import monotonic, sleep

import torch
from flwr.app import ArrayRecord, ConfigRecord, Context, Message, RecordDict
from flwr.clientapp import ClientApp
from torch.utils.data import DataLoader

from pytorchexample import fedqs, task

app = ClientApp()


@app.query("partition")
def partition_id(msg: Message, context: Context):
    return Message(RecordDict({"info": ConfigRecord({"partition": context.node_config["partition-id"]})}),
                   reply_to=msg)


def loaders(cfg, context, seed):
    partition = context.node_config["partition-id"]
    split = task.local_data(partition, context.node_config["num-partitions"],
                            cfg["DATA_DISTRIBUTION"], cfg["DIRICHLET_ALPHA"], cfg["SEED"],
                            cfg.get("DATASET", "CIFAR10"))
    return (DataLoader(split["train"], batch_size=cfg["BATCH_SIZE"], shuffle=True,
                       generator=torch.Generator().manual_seed(seed)),
            DataLoader(split["test"], batch_size=cfg["BATCH_SIZE"]))


@app.train()
def train(msg: Message, context: Context):
    torch.set_num_threads(1)
    cfg = msg.content["config"]
    partition = context.node_config["partition-id"]
    sequence = context.state.get("training", ConfigRecord({"sequence": 0}))
    seed = cfg["SEED"] + 100_003 * partition + sequence["sequence"]
    trainloader, validation = loaders(cfg, context, seed)
    initial = msg.content["arrays"].to_torch_state_dict()
    model = task.Net(cfg.get("DATASET", "CIFAR10"))
    model.load_state_dict(initial)
    lr = cfg["INITIAL_LR"] if cfg["ENABLE_FEDQS"] else cfg.get("LEARNING_RATE", cfg["INITIAL_LR"])
    momentum = 0.9 if cfg["ENABLE_FEDQS"] else cfg.get("MOMENTUM", 0.9)
    category, similarity, spread, feedback = "desativado", None, None, False
    started = monotonic()
    if cfg["ENABLE_FEDQS"]:
        meta, similarity = fedqs.history(context.state, msg.content["arrays"], cfg["version"], lr)
        category = fedqs.quadrant(cfg["frequency"], cfg["frequency_mean"], similarity, cfg["similarity_mean"])
        if category == "SSBC":
            _, _, classes = task.evaluate(model, validation)
            spread = fedqs.class_spread(classes)
        lr, momentum, feedback = fedqs.adapt(category, meta["lr"], cfg["frequency"],
                                             cfg["frequency_mean"], similarity, cfg["similarity_mean"], cfg, spread)
    training_start = monotonic()
    steps, samples, loss = task.train(model, trainloader, cfg["LOCAL_EPOCHS"], lr, momentum,
                                      cfg["GRADIENT_CLIP"], max_steps=cfg["MAX_BATCHES"])
    training_time = monotonic() - training_start
    if cfg["ENABLE_FEDQS"]:
        fedqs.remember_update(context.state, initial, model.state_dict(), lr, momentum)
    sequence["sequence"] += 1
    context.state["training"] = sequence
    artificial = (cfg["factor"] - 1) * training_time
    sleep(artificial)
    info = dict(partition=partition, version=cfg["version"], steps=steps, samples=samples,
                examples=len(trainloader.dataset), loss=loss, lr=lr, momentum=momentum, category=category,
                feedback=feedback, training_seconds=training_time, artificial_seconds=artificial,
                total_seconds=monotonic() - started)
    if similarity is not None:
        info["similarity"] = similarity
    if spread is not None:
        info["class_spread"] = spread
    return Message(RecordDict({"arrays": ArrayRecord(model.state_dict()), "info": ConfigRecord(info)}), reply_to=msg)


def recovery_momentum(cfg):
    return 0.9 if cfg["ENABLE_FEDQS"] else cfg.get("RECOVERY_MOMENTUM", cfg.get("MOMENTUM", 0.9))


@app.train("recovery")
def recover(msg: Message, context: Context):
    torch.set_num_threads(1)
    cfg = msg.content["config"]
    partition = context.node_config["partition-id"]
    # A recuperação tem uma semente e um otimizador locais, sem tocar no Context.state.
    loader, _ = loaders(cfg, context, cfg["SEED"] + 100_003 * partition + cfg["attempt"] + cfg["dispatch_version"])
    model = task.Net(cfg.get("DATASET", "CIFAR10"))
    model.load_state_dict(msg.content["arrays"].to_torch_state_dict())
    anchor = msg.content["anchor"].to_torch_state_dict()
    steps_requested = cfg["RECOVERY_STEPS"]
    started = monotonic()
    momentum = recovery_momentum(cfg)
    steps, samples, loss = task.train(model, loader, ceil(steps_requested / len(loader)), cfg["RECOVERY_LR"],
                                      momentum, None, max_steps=steps_requested,
                                      anchor=anchor, mu=cfg["PROXIMAL_MU"])
    elapsed = monotonic() - started
    info = ConfigRecord(dict(partition=partition, steps=steps, samples=samples, loss=loss,
                             original_id=cfg["original_id"], version=cfg["version"], attempt=cfg["attempt"],
                             lr=cfg["RECOVERY_LR"], momentum=momentum, training_seconds=elapsed,
                             artificial_seconds=0.0, total_seconds=elapsed))
    return Message(RecordDict({"arrays": ArrayRecord(model.state_dict()), "info": info}), reply_to=msg)

