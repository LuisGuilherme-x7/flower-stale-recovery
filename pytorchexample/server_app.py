"""Escalonamento semissíncrono sobre a Message API do Flower."""
from dataclasses import dataclass
from math import isfinite
from time import monotonic, sleep

import torch
from flwr.app import ArrayRecord, ConfigRecord, Message, MetricRecord, RecordDict
from flwr.serverapp import Grid, ServerApp
from flwr.serverapp.strategy.strategy_utils import aggregate_arrayrecords

from pytorchexample import fedqs, task
from pytorchexample.metrics import Observations
from pytorchexample.recovery import (
    RecoveryQueue, Update, aggregation_group, can_retry, eligible, recent_decision,
)

app = ServerApp()


@dataclass(slots=True)
class Job:
    node: int
    version: int
    dispatched: float
    update: Update | None


def fedavg(updates):
    """Usa a mesma função de ponderação da estratégia oficial."""
    records = [RecordDict({
        "arrays": item.arrays if item.candidate is None else item.candidate,
        "metrics": MetricRecord({"num-examples": item.examples}),
    }) for item in updates]
    return aggregate_arrayrecords(records, "num-examples")


def discover(grid, count, timeout):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        nodes = sorted(grid.get_node_ids())
        if len(nodes) == count:
            break
        sleep(0.1)
    else:
        raise TimeoutError("Os clientes esperados não ficaram disponíveis.")
    replies = grid.send_and_receive(
        [Message(RecordDict(), dst_node_id=node, message_type="query.partition") for node in nodes],
        timeout=timeout,
    )
    partitions = {msg.metadata.src_node_id: msg.content["info"]["partition"]
                  for msg in replies if msg.has_content()}
    if set(partitions.values()) != set(range(count)) or len(partitions) != count:
        raise RuntimeError("O Flower não confirmou uma partição distinta por cliente.")
    return partitions


class Experiment:
    def __init__(self, grid, cfg, partitions):
        self.grid, self.cfg, self.partitions = grid, cfg, partitions
        self.nodes = sorted(partitions, key=partitions.get)
        # A fila escolhe pelo ID estável da partição, independentemente do ID aleatório do Flower.
        self.node_ids = {partition: node for node, partition in partitions.items()}
        self.helpers = set(cfg["HELPER_PARTITIONS"]) if cfg["ENABLE_RECOVERY"] else set()
        self.slow = set(cfg["SLOW_PARTITIONS"])
        self.counts = dict.fromkeys(self.nodes, 0)
        self.similarities = dict.fromkeys(self.nodes, 0.0)
        self.latest = {}
        self.pending = {}
        self.buffer = []
        self.queue = RecoveryQueue(cfg["QUEUE_CAPACITY"])
        self.fifo_blocked = False
        self.formation_start = 0.0
        self.version = 0
        self.dataset = cfg.get("DATASET", "CIFAR10")
        self.model = task.Net(self.dataset)
        self.arrays = ArrayRecord(self.model.state_dict())
        self.obs = Observations(cfg["label"], self.queue.capacity)
        self.client_config = {key: value for key, value in cfg.items()
                              if type(value) in (int, float, bool, str)}

    def event(self, update, action, **details):
        self.obs.event(action, self.version, id=update.id, origem=self.partitions[update.node],
                       versao_origem=update.origin, idade=self.version - update.origin,
                       tentativa=update.attempts, ajudante=self.partitions.get(update.helper),
                       amostras=update.examples, **details)

    def idle(self):
        busy = {job.node for job in self.pending.values()}
        busy.update(item.node for item in self.buffer if item.candidate is None)
        return [self.partitions[node] for node in self.nodes if node not in busy]

    def dispatch(self, partition, update=None):
        node = self.node_ids[partition]
        cfg = dict(self.client_config, version=self.version)
        records = {"arrays": self.arrays}
        action = "train"
        if update is None:
            frequency, mean, similarity_mean = fedqs.indicators(self.counts, self.similarities, node)
            cfg.update(frequency=frequency, frequency_mean=mean, similarity_mean=similarity_mean,
                       factor=self.cfg["SLOW_FACTOR"] if partition in self.slow else 1.0)
        else:
            update.attempts += 1
            update.helper = node
            update.anchor_version = self.version
            records = {"arrays": update.arrays if update.candidate is None else update.candidate,
                       "anchor": self.arrays}
            cfg.update(original_id=update.id, attempt=update.attempts, version=update.origin,
                       dispatch_version=self.version)
            action = "train.recovery"
        size = self.obs.tensor_bytes(records.values())
        message = Message(RecordDict(dict(records, config=ConfigRecord(cfg))), dst_node_id=node, message_type=action)
        sent = list(self.grid.push_messages([message]))
        if len(sent) != 1 or not sent[0]:
            if update is None:
                self.obs.event("falha_tecnica", self.version, origem=partition, motivo="envio_normal")
                raise RuntimeError(f"Falha ao enviar treinamento à partição {partition}.")
            self.event(update, "falha_tecnica", motivo="envio_recuperacao", terminal_recuperacao=True)
            return
        started = self.obs.time()
        self.pending[sent[0]] = Job(node, self.version, started, update)
        if update is not None:
            self.event(update, "recuperacao_enviada", mensagem=sent[0])
        else:
            self.obs.event("treino_enviado", self.version, id=sent[0], origem=partition, versao_origem=self.version)
        self.obs.traffic(self.version, action, "envio", size)

    def promote(self):
        waiting = self.queue.waiting
        available = self.helpers.intersection(self.idle())
        blocked = bool(len(waiting) > 1 and available
                       and not (available - {self.partitions[waiting[0].node]})
                       and any(available - {self.partitions[item.node]} for item in list(waiting)[1:]))
        if blocked != self.fifo_blocked:
            self.obs.queue_event("bloqueio_inicio" if blocked else "bloqueio_fim",
                                 waiting[0].id if waiting else "", len(waiting), self.version)
            self.fifo_blocked = blocked
        while (job := self.queue.take(self.helpers, self.idle(), self.partitions)) is not None:
            update, helper = job
            self.obs.queue_event("saida", update.id, len(self.queue.waiting), self.version)
            self.dispatch(helper, update)

    def route(self, update):
        if not self.helpers:
            self.event(update, "descarte", motivo="obsoleta")
            return
        self.promote()
        decision, helper = self.queue.offer(update, self.helpers, self.idle(), self.partitions)
        if decision == "direto":
            self.dispatch(helper, update)
        elif decision == "entrada":
            self.obs.queue_event("entrada", update.id, len(self.queue.waiting), self.version)
        else:
            if decision == "fila_cheia":
                self.obs.queue_event("fila_cheia", update.id, len(self.queue.waiting), self.version)
            self.event(update, "descarte", motivo=decision)

    def assess(self, update, buffered=False):
        accepted, details = recent_decision(update, self.arrays, self.latest, self.version, self.cfg["RECENT_WINDOW"])
        self.event(update, "recuperacao_revalidada" if buffered and accepted else
                   "recuperacao_aceita" if accepted else
                   "recuperacao_retirada" if buffered else "recuperacao_rejeitada", **details)
        if accepted:
            return True
        if buffered:
            self.buffer.remove(update)
        if can_retry(update, self.cfg["MAX_RECOVERY_ATTEMPTS"]):
            self.event(update, "retentativa")
            self.route(update)
        else:
            self.event(update, "descarte", motivo="tentativas_esgotadas")
        return False

    def collect(self, after_stop=False):
        fresh, candidates = [], []
        for reply in self.grid.pull_messages(tuple(self.pending)):
            message_id = reply.metadata.reply_to_message_id
            job = self.pending.get(message_id)
            if job is None or reply.metadata.src_node_id != job.node:
                continue
            del self.pending[message_id]
            arrival = self.obs.time()
            update = job.update
            original_id = message_id if update is None else update.id
            if reply.has_error() or not reply.has_content():
                self.obs.event("falha_tecnica", self.version, id=original_id, origem=self.partitions[job.node],
                               terminal_recuperacao=update is not None, mensagem=message_id, apos_encerramento=after_stop,
                               motivo=str(reply.error) if reply.has_error() else "resposta_vazia")
                continue
            info, arrays = reply.content["info"], reply.content["arrays"]
            if (info["partition"] != self.partitions[job.node]
                    or info["version"] != (job.version if update is None else update.origin)
                    or (update is not None and (info["original_id"] != original_id
                                                or info["attempt"] != update.attempts
                                                or info["steps"] != self.cfg["RECOVERY_STEPS"]))):
                self.obs.event("falha_tecnica", self.version, id=original_id, origem=self.partitions[job.node], mensagem=message_id,
                               motivo="identidade_divergente", terminal_recuperacao=update is not None,
                               apos_encerramento=after_stop)
                continue
            mode = "train" if update is None else "train.recovery"
            self.obs.traffic(self.version, mode, "recebimento", self.obs.tensor_bytes([arrays]), after_stop)
            self.obs.client(mode, self.version, original_id, message_id, info, arrival,
                            arrival - job.dispatched, after_stop,
                            normal_attempt=0 if update is None else update.attempts)
            if after_stop:
                continue
            if update is None:
                item = Update(message_id, job.node, job.version, self.version, info["examples"], arrays,
                              arrival, info.get("similarity"))
                self.latest[job.node] = (item.id, item.origin, arrays)
                self.event(item, "chegada", chegada_s=arrival)
                fresh.append(item)
            else:
                update.candidate = arrays
                candidates.append(update)
        if after_stop:
            return
        # Clientes com resposta normal elegível aguardam a agregação antes de outro despacho.
        for item in fresh:
            if eligible(self.version, item.origin, self.cfg["MAX_STALENESS"]):
                item.buffered_at = item.arrival
                self.buffer.append(item)
            else:
                self.event(item, "obsoleta", etapa="chegada")
        self.promote()
        for update in candidates:
            if self.assess(update):
                update.buffered_at = self.obs.time()
                self.buffer.append(update)
        for item in fresh:
            if not eligible(self.version, item.origin, self.cfg["MAX_STALENESS"]):
                self.route(item)

    def aggregate(self):
        for item in tuple(self.buffer):
            if item.candidate is None and not eligible(self.version, item.origin, self.cfg["MAX_STALENESS"]):
                self.buffer.remove(item)
                self.event(item, "obsoleta", etapa="buffer")
                self.route(item)
        while group := aggregation_group(self.buffer, self.cfg["AGGREGATION_SIZE"]):
            if all(self.assess(item, buffered=True) for item in group if item.candidate is not None):
                break
        else:
            return False
        formed = self.obs.time()
        self.obs.event("grupo_formado", self.version, tamanho=len(group),
                       formacao_s=formed-self.formation_start)
        arrays = fedavg(group)
        self.model.load_state_dict(arrays.to_torch_state_dict())
        for item in group:
            self.buffer.remove(item)
            # Participação e peso continuam atribuídos à origem científica da atualização.
            self.counts[item.node] += 1
            if item.similarity is not None:
                self.similarities[item.node] = item.similarity
            self.event(item, "agregada", recuperada=item.candidate is not None,
                       versao_resultante=self.version + 1, tarefas_ativas=len(self.pending),
                       espera_buffer_s=(self.obs.time()-item.buffered_at if item.buffered_at is not None else None),
                       versao_ancora=item.anchor_version,
                       idade_ancora=(self.version-item.anchor_version if item.anchor_version is not None else None))
        self.arrays = arrays
        self.version += 1
        self.record_version()
        self.formation_start = self.obs.time()
        return True

    def record_version(self):
        scheduled = self.version == self.cfg["NUM_ROUNDS"] or self.version % self.cfg.get("EVALUATION_INTERVAL", 1) == 0
        if scheduled:
            self.evaluate()
        else:
            self.obs.global_row(self.version, None, None, len(self.buffer), len(self.pending),
                                evaluation_seconds=0.0,
                                helpers_busy=sum(job.update is not None for job in self.pending.values()))

    def evaluate(self):
        started = monotonic()
        loss, accuracy, _ = task.evaluate(self.model, task.global_test(self.dataset))
        if not isfinite(loss) or not isfinite(accuracy):
            raise ArithmeticError("Avaliação global não finita.")
        self.obs.global_row(self.version, accuracy, loss, len(self.buffer), len(self.pending),
                            evaluation_seconds=monotonic()-started,
                            helpers_busy=sum(job.update is not None for job in self.pending.values()))
        recovered = sum(row["evento"] == "recuperacao_enviada" for row in self.obs.events)
        print(f"{self.cfg['label']} | agregação {self.version}/{self.cfg['NUM_ROUNDS']} | "
              f"acurácia {accuracy:.2f}% | loss {loss:.4f} | fila {len(self.queue.waiting)} | "
              f"tentativas {recovered} | {self.obs.time():.1f} s", flush=True)

    def run(self):
        # Exclui a abertura inicial do conjunto público da janela de operação.
        task.global_test(self.dataset)
        self.obs.start = monotonic()
        self.record_version()
        progress = self.obs.time()
        self.formation_start = progress
        limit = self.cfg["NUM_ROUNDS"]
        timeout = self.cfg["PROGRESS_TIMEOUT"]
        while self.version < limit:
            self.collect()
            while self.version < limit and self.aggregate():
                progress = self.obs.time()
            if self.version == limit:
                break
            self.promote()
            for partition in self.idle():
                self.dispatch(partition)
            if self.obs.time() - progress >= timeout:
                raise TimeoutError("O cenário ficou sem progresso de agregação.")
            sleep(0.05)
        self.obs.stop = self.obs.time()
        for update in self.buffer:
            self.event(update, "pendente", motivo="buffer")
        for update in self.queue.waiting:
            self.event(update, "pendente", motivo="fila")
        for message_id, job in self.pending.items():
            if job.update is None:
                self.obs.event("pendente", self.version, id=message_id, origem=self.partitions[job.node],
                               motivo="treino_ativo", versao_origem=job.version)
            else:
                self.event(job.update, "pendente", motivo="recuperacao_ativa")
        # Colhe o custo executado das tarefas já enviadas, fora da janela científica.
        deadline = monotonic() + timeout
        while self.pending and monotonic() < deadline:
            self.collect(after_stop=True)
            if self.pending:
                sleep(0.05)
        for message_id, job in self.pending.items():
            self.obs.event("pendente_sem_medicao", self.version,
                           id=message_id if job.update is None else job.update.id, mensagem=message_id,
                           origem=self.partitions[job.node])
        self.obs.drain_end = self.obs.time()
        return self.obs


def execute(grid: Grid, cfg):
    torch.set_num_threads(2)
    partitions = discover(grid, cfg["NUM_CLIENTS"], cfg["PROGRESS_TIMEOUT"])
    torch.manual_seed(cfg["SEED"])
    return Experiment(grid, cfg, partitions).run()


@app.main()
def main(grid, context):
    """Entrada opcional para o Deployment Runtime com configuração JSON."""
    import json

    from pytorchexample.metrics import export

    cfg = json.loads(context.run_config["experiment"])
    export(cfg["output"], [(cfg, execute(grid, cfg))])


