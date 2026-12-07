"""Registros do experimento e métricas acumuladas de M01 a M09."""
import csv
from math import prod
from pathlib import Path
from statistics import mean
from time import monotonic

import numpy as np

METRIC_COLUMNS = {
    "accuracy": ("acuracia",),
    "loss": ("loss",),
    "computational_work": ("passos_normais", "passos_recuperacao", "passos_desperdicados", "passos_pendentes", "passos_agregados", "passos_falhas"),
    "communication": ("mb_normal", "mb_recuperacao"),
    "staleness": ("idade_chegada", "idade_agregada"),
    "throughput": ("vazao_chegada", "vazao_recuperacao", "vazao_descarte", "vazao_agregacao"),
    "drop": ("drop",),
    "queue_utilization": ("utilizacao", "utilizacao_media"),
    "mrt": ("mrt",),
}


class Observations:
    def __init__(self, label, capacity):
        self.label, self.capacity = label, capacity
        self.start = monotonic()
        self.stop = None
        self.drain_end = None
        self.events, self.queue, self.clients, self.global_rows, self.transfers = [], [], [], [], []

    def time(self):
        return monotonic() - self.start

    def event(self, kind, version, **details):
        self.events.append(dict(cenario=self.label, tempo_s=self.time(), versao=version, evento=kind, **details))

    def queue_event(self, kind, original_id, occupancy, version):
        self.queue.append(dict(cenario=self.label, tempo_s=self.time(), versao=version, evento=kind,
                               id=original_id, ocupacao=occupancy, capacidade=self.capacity))

    def client(self, mode, version, original_id, message, info, arrival, wall_time, after_stop, normal_attempt):
        self.clients.append(dict(cenario=self.label, tempo_s=arrival, versao=version, id=original_id,
                                 mensagem=message, modo=mode, tempo_servidor_s=wall_time,
                                 apos_encerramento=after_stop, tentativa=normal_attempt, **dict(info)))

    def global_row(self, version, accuracy, loss, buffer_size, active, **measurements):
        self.global_rows.append(dict(cenario=self.label, tempo_s=self.time(), agregacao=version, acuracia=accuracy,
                                     loss=loss, buffer=buffer_size, tarefas_ativas=active, **measurements))

    @staticmethod
    def tensor_bytes(records):
        return sum(prod(array.shape) * np.dtype(array.dtype).itemsize
                   for record in records for array in record.values())

    def traffic(self, version, mode, direction, size, after_stop=False):
        self.transfers.append(dict(tempo_s=self.time(), versao=version, modo=mode, direcao=direction,
                                   bytes_tensores=size, apos_encerramento=after_stop))

    def calculate(self, until, version, *, final=False):
        events = [row for row in self.events if row["tempo_s"] <= until]
        arrivals = {row["id"]: row for row in events if row["evento"] == "chegada"}
        resolved = {row["id"]: row for row in events if row["evento"] in ("descarte", "agregada")}
        failed = {row.get("id") for row in events if row["evento"] == "falha_tecnica"}
        dropped = sum(row["evento"] == "descarte" for row in resolved.values())
        aggregated = [row for row in resolved.values() if row["evento"] == "agregada"]
        recovered = sum(row["recuperada"] for row in aggregated)
        elapsed = until or 1.0
        work = {"train": 0, "train.recovery": 0}
        cost = dict(agregados=0, desperdicados=0, falhas=0, pendentes=0)
        for row in self.clients:
            if row["tempo_s"] > until or row.get("apos_encerramento"):
                continue
            steps = row["steps"]
            work[row["modo"]] += steps
            resolution = resolved.get(row["id"])
            if resolution is None:
                outcome = "falhas" if row["id"] in failed else "pendentes"
            elif resolution["evento"] == "descarte":
                outcome = "desperdicados"
            else:
                # As tentativas s?o continua??o do candidato anterior.
                outcome = "agregados"
            cost[outcome] += steps
        traffic = {"train": 0, "train.recovery": 0}
        for transfer in self.transfers:
            if transfer["tempo_s"] <= until:
                traffic[transfer["modo"]] += transfer["bytes_tensores"]
        instantaneous, average = queue_utilization(self.queue, self.capacity, until)
        durations = [row["tempo_s"] - arrivals[key]["chegada_s"]
                     for key, row in resolved.items() if key in arrivals]
        return dict(
            passos_normais=work["train"], passos_recuperacao=work["train.recovery"],
            **{f"passos_{key}": value for key, value in cost.items()},
            mb_normal=traffic["train"] / 1e6, mb_recuperacao=traffic["train.recovery"] / 1e6,
            idade_chegada=average_or_none([row["idade"] for row in arrivals.values()]),
            idade_agregada=average_or_none([row["idade"] for row in aggregated]),
            vazao_chegada=len(arrivals) / elapsed, vazao_recuperacao=recovered / elapsed,
            vazao_descarte=dropped / elapsed, vazao_agregacao=version / elapsed,
            drop=100 * dropped / len(arrivals) if arrivals else None,
            utilizacao=instantaneous, utilizacao_media=average, mrt=average_or_none(durations),
        )

    def summary(self, cfg):
        value = self.global_rows[-1]
        arrived = {row["id"] for row in self.events if row["evento"] == "chegada"}
        failed = {row.get("id") for row in self.events if row["evento"] == "falha_tecnica"
                  and not row.get("apos_encerramento")}
        pending = {row["id"] for row in self.events if row["evento"] == "pendente"}
        aggregated = {row["id"] for row in self.events if row["evento"] == "agregada"}
        discarded = {row["id"] for row in self.events if row["evento"] == "descarte"}
        received_pending = pending & arrived
        terminal = failed & arrived
        buckets = (aggregated, discarded, received_pending, terminal)
        if set.union(*buckets) != arrived or sum(map(len, buckets)) != len(arrived):
            raise ValueError("As atualiza??es recebidas n?o fecham por destino.")
        blocked_start = None
        blocked_count, blocked_seconds = 0, 0.0
        for row in self.queue:
            if row["evento"] == "bloqueio_inicio":
                blocked_start = row["tempo_s"]
                blocked_count += 1
            elif row["evento"] == "bloqueio_fim" and blocked_start is not None:
                blocked_seconds += row["tempo_s"] - blocked_start
                blocked_start = None
        if blocked_start is not None:
            blocked_seconds += self.stop - blocked_start
        drained = [r for r in self.clients if r.get("apos_encerramento")]
        metrics = self.calculate(self.stop, value["agregacao"])
        measured = metrics["passos_normais"] + metrics["passos_recuperacao"]
        if measured != sum(metrics[f"passos_{name}"] for name in ("agregados", "desperdicados", "falhas", "pendentes")):
            raise ValueError("Parti??o de custos computacionais inconsistente.")
        evaluations = [r for r in self.global_rows if r["acuracia"] is not None]
        evaluation_time = sum(r.get("evaluation_seconds", 0) for r in evaluations)
        return dict(value, tempo_s=self.stop, avaliacoes=len(evaluations),
                    avaliacao_total_s=evaluation_time, avaliacao_pct=100*evaluation_time/self.stop,
                    drenagem_s=self.drain_end-self.stop if self.drain_end is not None else None,
                    passos_pos_corte=sum(r["steps"] for r in drained),
                    exemplos_pos_corte=sum(r.get("samples",0) for r in drained),
                    exemplos_janela=sum(r.get("samples",0) for r in self.clients if not r.get("apos_encerramento")),
                    proporcao_desperdicio=100*metrics["passos_desperdicados"]/measured if measured else None,
                    vazao_contribuicoes=len(aggregated)/self.stop,
                    formacao_media_s=average_or_none([r["formacao_s"] for r in self.events if r["evento"]=="grupo_formado"]),
                    obsoletas=sum(r["evento"]=="obsoleta" for r in self.events),
                    agregadas=len(aggregated), pendentes_recebidas=len(received_pending),
                    falhas_terminais_recebidas=len(terminal), tarefas_sem_chegada_pendentes=len(pending-arrived),
                    falhas_antes_chegada=len(failed-arrived), bloqueios_fifo=blocked_count,
                    bloqueio_fifo_s=blocked_seconds,
                    treinos_enviados=sum(r["evento"] == "treino_enviado" for r in self.events),
                    tentativas_recuperacao=sum(r["evento"] == "recuperacao_enviada" for r in self.events),
                    aceitacoes=sum(r["evento"] == "recuperacao_aceita" for r in self.events),
                    revogacoes=sum(r["evento"] == "recuperacao_retirada" for r in self.events), lentos=len(cfg["SLOW_PARTITIONS"]),
                    percentual_lentos=cfg["EFFECTIVE_SLOW_PERCENTAGE"], originais_recebidas=len(arrived),
                    descartadas=sum(r["evento"] == "descarte" for r in self.events),
                    recuperadas_agregadas=sum(r["evento"] == "agregada" and r["recuperada"] for r in self.events),
                    falhas_tecnicas=len(failed), pendentes=len(pending),
                    pendentes_sem_medicao=sum(r["evento"] == "pendente_sem_medicao" for r in self.events),
                    **metrics)


def average_or_none(values):
    return mean(values) if values else None


def queue_utilization(events, capacity, until):
    if capacity == 0:
        return None, None
    area, previous, occupancy = 0.0, 0.0, 0
    for row in events:
        current = row["tempo_s"]
        if current > until:
            break
        area += occupancy * (current - previous)
        previous, occupancy = current, row["ocupacao"]
    area += occupancy * (until - previous)
    return 100 * occupancy / capacity, 100 * area / (capacity * until) if until else 0.0


def write_csv(path, rows, columns=()):
    fields = columns or list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def export(output, results, *, metric_charts=True):
    from pytorchexample.plots import plot, timeline

    output = Path(output)
    data = output / "Dados"
    data.mkdir(parents=True, exist_ok=True)
    rows, clients, events, queue, summaries = [], [], [], [], []
    curves = {}
    flags = results[0][0]["METRICS"]
    disabled = {column for key, columns in METRIC_COLUMNS.items() if not flags[key] for column in columns}

    def select(row):
        return {key: value for key, value in row.items() if key not in disabled}

    for cfg, obs in results:
        points = [dict(row, **obs.calculate(row["tempo_s"], row["agregacao"], final=row is obs.global_rows[-1])) for row in obs.global_rows]
        summary = obs.summary(cfg)
        rows.extend(select(row) for row in points)
        summaries.append(select(summary))
        clients.extend(obs.clients)
        events.extend(obs.events)
        if flags["communication"]:
            events.extend(dict(row, cenario=cfg["label"], evento="comunicacao") for row in obs.transfers)
        queue.extend(obs.queue)
        times = {0.0, obs.stop}
        times.update(row["tempo_s"] for row in obs.queue)
        times.update(row["tempo_s"] for row in obs.events
                     if row["evento"] in ("chegada", "agregada", "descarte") and row["tempo_s"] <= obs.stop)
        curve = []
        for time in sorted(times):
            version = max((row["versao_resultante"] for row in obs.events
                           if row["evento"] == "agregada" and row["tempo_s"] <= time), default=0)
            curve.append(dict(tempo_s=time, **obs.calculate(time, version)))
        curves[cfg["label"]] = points, curve
    write_csv(data / "metricas_globais.csv", rows)
    write_csv(data / "metricas_clientes.csv", clients)
    write_csv(data / "eventos_atualizacoes.csv", events)
    if flags["queue_utilization"]:
        write_csv(data / "eventos_fila.csv", queue,
                  ["cenario", "tempo_s", "versao", "evento", "id", "ocupacao", "capacidade"])
    write_csv(data / "resumo_cenarios.csv", summaries)
    if metric_charts:
        plot(output / "Graficos", curves, flags)
    for index, (cfg, obs) in enumerate(results, 1):
        charts = output / "Graficos"
        timeline(charts if len(results) == 1 else charts / f"Cenario_{index:02d}", cfg, obs)


