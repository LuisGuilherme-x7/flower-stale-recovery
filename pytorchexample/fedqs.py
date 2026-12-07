"""Equações de classificação e treinamento local do FedQS."""
from math import isfinite

import torch
from flwr.app import ArrayRecord, ConfigRecord


def vector(parameters):
    return torch.cat([parameters[key].reshape(-1).double() for key in sorted(parameters)])


def cosine(a, b):
    if a is None or b is None:
        return None
    norm = float(a.norm() * b.norm())
    if norm <= 0 or not isfinite(norm):
        return None
    return float((torch.dot(a, b) / norm).clamp(-1, 1))


def indicators(counts, similarities, node):
    """Equações 1–2. Clientes ainda sem observação contribuem com zero."""
    total = sum(counts.values())
    frequency = counts[node] / total if total else 0.0
    return frequency, (1 / len(counts) if total else 0.0), sum(similarities.values()) / len(counts)


def quadrant(frequency, average_frequency, similarity, average_similarity):
    if similarity is None or average_frequency == 0:
        return "inicial"
    return ("F" if frequency > average_frequency else "S") + ("WBC" if similarity >= average_similarity else "SBC")


def class_spread(accuracy_by_class):
    """Reproduz a correção do código original para classes com menos de dez exemplos."""
    scores = [100 * correct / total * (0.5 if total < 10 else 1)
              for correct, total in accuracy_by_class if total]
    return max(scores) - min(scores) if scores else 0.0


def adapt(kind, lr, frequency, average_frequency, similarity, average_similarity, cfg, spread=None):
    feedback = kind == "FSBC" or (kind == "SSBC" and spread is not None and spread >= 30)
    direction = {"FWBC": -1, "SWBC": 1, "SSBC": 1}.get(kind, 0)
    # O código limita F a 9. Frequência zero usa o limite da razão pela direita.
    ratio = min(average_frequency / frequency, 9) if frequency > 0 else 9
    lr = min(cfg["MAX_LR"], max(cfg["MIN_LR"], lr + direction * cfg["LR_CHANGE_RATE"] * ratio))
    if feedback:
        return lr, 0.0, True
    momentum = cfg["INITIAL_MOMENTUM"]
    if kind != "inicial" and average_similarity != 0 and similarity != 0:
        correction = similarity / average_similarity - 1
        if isfinite(correction):
            momentum += cfg["MOMENTUM_CHANGE_RATE"] * correction
    return lr, min(cfg["MAX_MOMENTUM"], max(0.0, momentum)), False


def history(state, model, version, initial_lr):
    """Mantém as últimas duas versões distintas recebidas pelo cliente."""
    meta = state.get("fedqs", ConfigRecord({"version": -1, "previous": -1, "lr": initial_lr}))
    previous = state.get("global-previous")
    current = state.get("global-current")
    if version != meta["version"]:
        previous = current
        if previous is not None:
            state["global-previous"] = previous
        state["global-current"] = model
        meta["previous"] = meta["version"]
        meta["version"] = version
    state["fedqs"] = meta
    local = state.get("local-delta")
    similarity = None
    if previous is not None and local is not None:
        a, b = model.to_torch_state_dict(), previous.to_torch_state_dict()
        similarity = cosine(vector({k: a[k] - b[k] for k in a}), vector(local.to_torch_state_dict()))
    return meta, similarity


def remember_update(state, initial, trained, lr, momentum):
    state["local-delta"] = ArrayRecord({k: trained[k] - initial[k] for k in initial})
    state["fedqs"]["lr"] = lr
    state["fedqs"]["momentum"] = momentum
