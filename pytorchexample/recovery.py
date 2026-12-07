"""Fila FIFO e critério Recent da proposta FLOWER_N2."""
from collections import deque
from dataclasses import dataclass
from itertools import combinations

from flwr.app import ArrayRecord

from pytorchexample.fedqs import cosine, vector


@dataclass(slots=True)
class Update:
    id: str
    node: int
    origin: int
    received_version: int
    examples: int
    arrays: ArrayRecord
    arrival: float
    similarity: float | None = None
    attempts: int = 0
    candidate: ArrayRecord | None = None
    helper: int | None = None
    anchor_version: int | None = None
    buffered_at: float | None = None


def eligible(version, origin, limit):
    return 0 <= version - origin <= limit


class RecoveryQueue:
    def __init__(self, capacity):
        self.capacity = capacity
        self.waiting = deque()

    def offer(self, update, helpers, idle, partitions):
        """Usa vagas de espera apenas quando o atendimento direto é inviável."""
        possible = set(helpers) - {partitions[update.node]}
        if not possible:
            return "sem_ajudante", None
        if not self.waiting and (available := possible.intersection(idle)):
            return "direto", min(available)
        if len(self.waiting) >= self.capacity:
            return "fila_cheia", None
        self.waiting.append(update)
        return "entrada", None

    def take(self, helpers, idle, partitions):
        if self.waiting:
            available = set(helpers).intersection(idle) - {partitions[self.waiting[0].node]}
            if available:
                return self.waiting.popleft(), min(available)
        return None


def can_retry(update, limit):
    return update.attempts < limit


def recent_decision(update, global_arrays, latest, version, window):
    """Candidato deve melhorar a origem e alcançar a divergência média Recent."""
    reference = vector(global_arrays.to_torch_state_dict())

    def distance(record):
        similarity = cosine(vector(record.to_torch_state_dict()), reference)
        return 1 - similarity if similarity is not None else None

    before, after = distance(update.arrays), distance(update.candidate)
    distances = [distance(arrays) for task, origin, arrays in latest.values()
                 if task != update.id and eligible(version, origin, window)]
    valid = bool(distances) and all(value is not None for value in distances)
    threshold = sum(distances) / len(distances) if valid else None
    accepted = (before is not None and after is not None and threshold is not None
                and after < before and after <= threshold)
    return accepted, dict(divergencia_original=before, divergencia_candidato=after, limiar_recent=threshold)


def aggregation_group(buffer, size):
    """Prioriza a ordem do buffer e a composição mista do FLOWER_N2."""
    if len(buffer) < size or not any(item.candidate is None for item in buffer):
        return ()
    return next((group for group in combinations(buffer, size)
                 if len({item.node for item in group}) == size
                 and any(item.candidate is None for item in group)
                 and len({item.helper if item.candidate is not None else item.node
                          for item in group}) == size), ())


