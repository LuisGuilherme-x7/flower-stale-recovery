"""Figuras A07B reproduzíveis a partir da telemetria já gravada."""
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

import numpy as np

from estudos_a07 import ROOT, STUDIES, csvs_ok
from graficos_a07 import AXES, METRICS, bands, draw, enrich, grouped_data, stats
from pytorchexample.metrics import write_csv


def points(data):
    """Uma observação por semente e valor do parâmetro."""
    curve = {}
    for label, groups in data.items():
        groups = {x: [v for v in ys if v is not None] for x, ys in groups.items()}
        axis = np.array(sorted(groups))
        if not any(groups.values()):
            continue
        averaged = np.array([mean(groups[x]) if groups[x] else np.nan for x in axis])
        errors = np.array([stdev(groups[x]) if len(groups[x]) > 1 else np.nan for x in axis])
        curve[label] = (axis, averaged, errors if np.isfinite(errors).any() else None, None)
    return curve


def outcome_records(events, queue, clients, end):
    events = [r for r in events if float(r["tempo_s"]) <= end]
    arrivals = {r["id"]: float(r["chegada_s"]) for r in events if r["evento"] == "chegada"}
    resolved = {r["id"]: r for r in events if r["evento"] in {"agregada", "descarte"}}
    pending = {r["id"] for r in events if r["evento"] == "pendente"} & arrivals.keys()
    if set(resolved) & pending or set(resolved) | pending != arrivals.keys():
        raise ValueError("As atualizações recebidas não se conservam até o encerramento.")
    outcomes = defaultdict(list)
    for key, row in resolved.items():
        label = ("Descartadas" if row["evento"] == "descarte" else
                 "Recuperadas e agregadas" if row["recuperada"] == "True" else "Agregadas normalmente")
        outcomes[label].append(float(row["tempo_s"]) - arrivals[key])

    entered = {}
    waits = []
    queued = defaultdict(list)
    for row in queue:
        t = float(row["tempo_s"])
        if t > end:
            continue
        key = row["id"]
        if row["evento"] == "entrada":
            entered[key] = row
        elif row["evento"] == "saida" and key in entered:
            first = entered.pop(key)
            waits.append(t - float(first["tempo_s"]))
            queued[key].append((first, row))

    traces = defaultdict(list)
    for row in events:
        traces[row["id"]].append(row)
    replies = {r["mensagem"]: r for r in clients if r["modo"] == "train.recovery"}
    zoom = None
    dispatches, approvals, effective, failures = {}, {}, {}, {}
    attempts = []
    for r in events:
        key, event = r["id"], r["evento"]
        if event == "recuperacao_enviada":
            dispatches.setdefault(key, r)
        if event == "recuperacao_aceita":
            approvals.setdefault(key, r)
        if event in {"recuperacao_aceita", "recuperacao_rejeitada"}:
            attempts.append(dict(id=key, tentativa=r["tentativa"], decisao=event, versao_global=r["versao"],
                                 antes=r["divergencia_original"], depois=r["divergencia_candidato"],
                                 limiar_recent=r["limiar_recent"]))
        if event == "descarte" and key in dispatches:
            failures[key] = r
        if event == "agregada" and r["recuperada"] == "True":
            effective[key] = r
            if zoom is not None and (r["tentativa"] != "1" or zoom[-1]["tentativa"] == "1"):
                continue
            trace = traces[key]
            accepted = next((x for x in trace if x["evento"] == "recuperacao_aceita"
                             and x["tentativa"] == r["tentativa"]), None)
            retry_dispatch = next((x for x in trace if x["evento"] == "recuperacao_enviada"
                                   and x["tentativa"] == r["tentativa"]), None)
            checks = {x["evento"]: x for x in trace}
            if accepted and retry_dispatch and "recuperacao_revalidada" in checks:
                sent_at = float(retry_dispatch["tempo_s"])
                pairs = [pair for pair in queued[key] if float(pair[1]["tempo_s"]) <= sent_at]
                reply = replies.get(retry_dispatch["mensagem"])
                if pairs and reply:
                    entry, leave = pairs[-1]
                    zoom = (checks, entry, leave, retry_dispatch, reply, accepted, r)
    flow = {"Encaminhadas": dispatches, "Aprovadas pelo Recent": approvals,
            "Recuperadas e agregadas": effective, "Falha definitiva": failures}
    if set(dispatches) != set(effective) | set(failures) | (pending & dispatches.keys()):
        raise ValueError("As atualizações encaminhadas não se conservam até o encerramento.")
    return outcomes, waits, pending, arrivals, flow, attempts, zoom


def timeline(folder, zoom, *, details=False):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    trace, entry, leave, dispatch, reply, approval, aggregation = zoom
    def at(row):
        return float(row["tempo_s"])
    start = at(trace["treino_enviado"])
    end = at(aggregation)
    fig, ax = plt.subplots(figsize=(9, 4.8), layout="constrained")
    intervals = [
        ("Treinamento normal", start, at(trace["chegada"]), "#2563eb"),
        ("Espera na fila", at(entry), at(leave), "#d97706"),
        (f"Reprocessamento · ajudante {dispatch['ajudante']}", at(dispatch), at(reply), "#7e22ce"),
    ]
    for y, (label, a, b, color) in enumerate(intervals):
        ax.plot([a-start, b-start], [y, y], color=color, lw=4, marker="|")
    milestones = [("Chegada", trace["chegada"]), ("Obsolescência", trace["obsoleta"]),
                  ("Entrada na fila", entry), ("Seleção do ajudante", leave),
                  ("Aprovação Recent", approval), ("Revalidação", trace["recuperacao_revalidada"]),
                  ("Agregação", aggregation)]
    for y, (label, row) in enumerate(milestones, 3):
        ax.plot(at(row)-start, y, marker="D" if label=="Agregação" else "o",
                color="#15803d" if label=="Agregação" else "#475569", ls="none")
    interval_labels = [r[0] for r in intervals]
    milestone_labels = [label for label,_ in milestones]
    if details:
        interval_labels[0] += f" · C{trace['treino_enviado']['origem']}, v{trace['treino_enviado']['versao_origem']}"
        milestone_labels = [f"{label} · v{row.get('versao_resultante') or row['versao']}" for label,row in milestones]
    ax.set(yticks=range(10), yticklabels=interval_labels+milestone_labels,
           xlabel="Tempo desde o envio do treino (s)", xlim=(-.02*(end-start), 1.04*(end-start)))
    ax.invert_yaxis()
    ax.grid(axis="x", alpha=.18)
    fig.savefig(folder/"Graficos/linha_do_tempo_ampliada.png", dpi=300, facecolor="white")
    plt.close(fig)


CONTRASTS = {
    "acuracia": ("Diferença de acurácia (p.p.)", False, False),
    "desperdicio": ("Redução do desperdício (%)", True, True),
    "passos": ("Redução do trabalho total (%)", True, True),
    "drop": ("Diferença da taxa de descarte (p.p.)", False, False),
    "vazao": ("Variação da vazão (%)", True, False),
    "tempo_s": ("Variação do tempo total (%)", True, False),
}
PERFORMANCE = {
    "EC02": ["WASTED_WORK", "MRT", "QUEUE_WAITING_TIME", "EFFECTIVE_RECOVERIES",
             "COMPUTATIONAL_WORK", "THROUGHPUT", "DROP", "QUEUE_UTILIZATION"],
    "EC03": ["EFFECTIVE_RECOVERIES", "QUEUE_WAITING_TIME", "MRT", "DROP",
             "QUEUE_UTILIZATION", "WASTED_WORK"],
}


def export_revision(folder, plan, flags):
    folder = Path(folder)
    study = plan["estudo"]
    x_label = STUDIES[study][4]
    for name in ("Dados", "Graficos", "Selecionados"):
        (folder/name).mkdir(parents=True, exist_ok=True)
    _, individual, participation = grouped_data(plan)
    write_csv(folder/"Dados/Resultados_por_Semente.csv", individual)
    write_csv(folder/"Dados/Resumo_Consolidado.csv", stats(individual))
    write_csv(folder/"Dados/Participacoes.csv", participation)
    curves = defaultdict(lambda: defaultdict(list))
    diagnoses = []
    comparisons = []
    attempt_rows = []
    flow_runs = defaultdict(lambda: defaultdict(list))
    cumulative = defaultdict(list)
    learning = defaultdict(lambda: defaultdict(list))
    zoom_sample = None
    delivered = {}
    values = sorted({row["valor"] for row in individual})
    if study == "EC01":
        labels = {value: f"{value:g}%" for value in values}
    else:
        singular, plural = ("ajudante","ajudantes") if study=="EC02" else ("vaga","vagas")
        labels = {value: f"{value:g} {singular if value==1 else plural}" for value in values}
    if len(values) > 4:
        chunks = [values[i:i+4] for i in range(0,len(values),4)]
    else:
        chunks = [values]
    for case in plan["casos"]:
        record = plan["resultados"].get(case["id"])
        if not record:
            continue
        value, policy = case["value"], case["policy"]
        cfg = case["cfg"]
        path = ROOT/record["path"]
        rows, events, clients, queue, summary = csvs_ok(path,cfg)
        enrich(rows,events,queue,summary,cfg)
        label = labels[value]
        learning[policy][label].append(rows)
        if policy != "Recover":
            continue
        end = float(summary["tempo_s"])
        outcomes, waits, pending, arrivals, flow, attempts, zoom = outcome_records(events,queue,clients,end)
        if zoom and (zoom_sample is None or (zoom[-1]["tentativa"]=="1" and zoom_sample[1][-1]["tentativa"]!="1")):
            zoom_sample = (case["id"], zoom)
        cumulative[label].append(rows)
        sent = len(flow["Encaminhadas"])
        agg = len(flow["Recuperadas e agregadas"])
        pending_sent = len(pending & flow["Encaminhadas"].keys())
        effectiveness = 100 * agg/sent if sent else None
        curves["efetividade"][value].append(effectiveness)
        per_outcome = {name: mean(outcomes[name]) if outcomes[name] else None for name in
                       ("Agregadas normalmente","Recuperadas e agregadas","Descartadas")}
        for name,y in per_outcome.items():
            curves[f"mrt:{name}"][value].append(y)
        for name,n in (("Agregadas",len(outcomes["Agregadas normalmente"])+len(outcomes["Recuperadas e agregadas"])),
                       ("Descartadas",len(outcomes["Descartadas"])),("Pendentes",len(pending))):
            curves[f"destino:{name}"][value].append(100*n/len(arrivals) if arrivals else None)
        diagnoses.append(dict(valor=value, semente=cfg["SEED"], recebidas=len(arrivals), pendentes=len(pending),
                               encaminhadas=sent, aprovadas=len(flow["Aprovadas pelo Recent"]), agregadas=agg,
                               falhas=len(flow["Falha definitiva"]), pendentes_encaminhadas=pending_sent,
                               efetividade=effectiveness, espera_media=mean(waits) if waits else None,
                               n_saidas_fila=len(waits), mrt=float(summary["mrt"]),
                               **{f"mrt_{k}": v for k,v in per_outcome.items()},
                               **{f"n_{k}": len(outcomes[k]) for k in per_outcome}))
        for name, records in flow.items():
            counts = defaultdict(int)
            for r in records.values():
                # O índice é a versão global vigente na ocasião do evento.
                counts[int(r["versao"])] += 1
            total = 0
            series = []
            for v in range(cfg["NUM_ROUNDS"]+1):
                total += counts[v]
                series.append({"agregacao":v,"total":total})
            flow_runs[value][name].append(series)
        for r in attempts:
            attempt_rows.append(dict(cenario=case["id"], valor=value, semente=cfg["SEED"], **r))
        for verdict, suffix in (("recuperacao_aceita", "aprovadas"),("recuperacao_rejeitada","rejeitadas")):
            pairs = [r for r in attempts if r["decisao"]==verdict and r["antes"]!="" and r["depois"]!=""]
            for field in ("antes","depois"):
                curves[f"cosseno:{field.title()} · {suffix}"][value].append(
                    mean(float(r[field]) for r in pairs) if pairs else None)
    if diagnoses:
        write_csv(folder/"Dados/Diagnostico_Recuperacao.csv", diagnoses)
    if attempt_rows:
        write_csv(folder/"Dados/Tentativas_Recent.csv", attempt_rows)

    def figure(stem, data, y, *, selected=False, x=x_label, **kwargs):
        created,_ = draw(folder,stem,data,x,y,selected,**kwargs)
        if created:
            delivered[stem]=(y,selected)

    def parameter(stem, label, key, *, selected=False):
        figure(stem, points({label:curves[key]}), label, selected=selected, discrete=True)

    for key, axis in (("ACCURACY","agregacao"),("ACCURACY_TIME","tempo_s"),("ACCURACY_WORK","passos")):
        if not flags.get("PLOT_"+key) or (study!="EC01" and key!="ACCURACY_TIME"):
            continue
        for n, chunk in enumerate(chunks, 1):
            data = {policy: bands({labels[value]: cohort[labels[value]] for value in chunk
                                   if labels[value] in cohort}, axis, "acuracia",
                                  observed_only=True) for policy,cohort in learning.items()}
            all_series = [r for cohort in data.values() for r in cohort.values()]
            if not all_series:
                continue
            xmin=min(r[0][0] for r in all_series)
            xmax=max(r[0][-1] for r in all_series)
            ymin=min(np.min(r[1]-(r[2] if r[2] is not None else 0)) for r in all_series)
            ymax=max(np.max(r[1]+(r[2] if r[2] is not None else 0)) for r in all_series)
            margin=max(1,(ymax-ymin)*.05)
            x_margin=max((xmax-xmin)*.02, 0.01)
            for policy, cohort in sorted(data.items()):
                suffix = "_" + {"Discard":"descarte","Recover":"recuperacao"}[policy] if study=="EC01" else ""
                stem = key + suffix + (f"_{n}" if len(chunks)>1 else "")
                figure(stem, cohort, "Acurácia (%)", x=AXES[axis], step=axis!="agregacao",
                       selected=key=="ACCURACY_TIME" and study=="EC01" and n==1,
                       legend="lower right",
                       limits=((xmin-x_margin,xmax+x_margin),(max(0,ymin-margin),min(100,ymax+margin))))
    if study == "EC01":
        paired = defaultdict(dict)
        for row in individual:
            paired[row["valor"],row["semente"]][row["politica"]] = row
        for key,(label,relative,reverse) in CONTRASTS.items():
            data = defaultdict(list)
            for (value, seed), pair in paired.items():
                if set(pair)!={"Discard","Recover"}:
                    continue
                a,b = (pair[policy][key] for policy in ("Discard","Recover"))
                delta = None if a is None or b is None else (a-b if reverse else b-a)
                if relative:
                    delta = 100*delta/a if delta is not None and a else None
                data[value].append(delta)
                comparisons.append(dict(valor=value,semente=seed,metrica=label,descarte=a,recuperacao=b,variacao=delta))
            figure(f"contraste_{key}", points({label:data}), label,
                   discrete=True, zero=True, selected=key in {"acuracia","desperdicio"})
        if comparisons:
            write_csv(folder/"Dados/Contrastes_Por_Politica.csv", comparisons)
        if flags.get("PLOT_EC02_PERFORMANCE"):
            for key in PERFORMANCE["EC02"]:
                if not flags.get("PLOT_"+key):
                    continue
                metric,label = METRICS[key]
                by_policy = defaultdict(lambda: defaultdict(list))
                for row in individual:
                    # No descarte não há ajudantes nem fila de recuperação.
                    if row["politica"]=="Discard" and key in {
                        "QUEUE_WAITING_TIME","QUEUE_UTILIZATION","EFFECTIVE_RECOVERIES"
                    }:
                        continue
                    policy = "Descarte" if row["politica"]=="Discard" else "Recuperação"
                    by_policy[policy][row["valor"]].append(row[metric])
                figure(key+"_por_percentual",points(by_policy),label,discrete=True)
            if flags.get("PLOT_MRT"):
                figure("MRT_por_desfecho",
                       points({k.removeprefix("mrt:"):v for k,v in curves.items() if k.startswith("mrt:")}),
                       "Tempo médio de resposta (s)",discrete=True)
    else:
        for i,key in enumerate(PERFORMANCE[study]):
            metric,label = METRICS[key]
            if flags.get("PLOT_"+key):
                for row in individual:
                    curves[key][row["valor"]].append(row[metric])
                parameter(key,label,key,selected=i<4 and (study!="EC03" or key!="DROP"))
        prefix = "mrt:" if study=="EC02" else "destino:"
        if study=="EC03" or flags.get("PLOT_MRT"):
            figure("MRT_por_desfecho" if study=="EC02" else "destino_atualizacoes",
                   points({k.removeprefix(prefix):v for k,v in curves.items() if k.startswith(prefix)}),
                   "Tempo médio de resposta (s)" if study=="EC02" else "Atualizações recebidas (%)",
                   selected=study=="EC03",discrete=True)

    if flags.get("PLOT_EFFECTIVE_RECOVERIES"):
        for n,chunk in enumerate(chunks,1):
            series = {labels[value]: cumulative[labels[value]] for value in chunk if labels[value] in cumulative}
            figure("recuperacoes_acumuladas"+(f"_{n}" if len(chunks)>1 else ""),
                   bands(series,"agregacao","recuperadas"),"Recuperações agregadas (atualizações)",
                   x=AXES["agregacao"],step=True)
    if flags.get("PLOT_RECOVERY_EFFECTIVENESS"):
        parameter("efetividade","Encaminhadas que foram agregadas (%)","efetividade")
    reference = next((row["valor"] for row in sorted(diagnoses,key=lambda r:r["valor"])
                      if row["encaminhadas"]),None)
    if flags.get("PLOT_RECOVERY_FLOW") and reference is not None:
        figure("fluxo_recuperacao",bands(flow_runs[reference],"agregacao","total"),
               "Atualizações distintas (acumulado)",x="Versão global vigente",step=True)
    if flags.get("PLOT_RECOVERY_SIMILARITY"):
        figure("distancia_cosseno",
               points({k.removeprefix("cosseno:"):v for k,v in curves.items() if k.startswith("cosseno:")}),
               "Distância cosseno (adimensional)",discrete=True)
    if flags.get("PLOT_RECOVERY_TIMELINE") and zoom_sample:
        case, zoom = zoom_sample
        timeline(folder,zoom)
        delivered["linha_do_tempo_ampliada"]=(f"Caso {case}, tentativa {zoom[-1]['tentativa']}",False)

    report(folder,plan,delivered,diagnoses,reference,zoom_sample,comparisons,individual)


def report(folder, plan, delivered, diagnostics, reference, sample, contrasts, individual):
    study = plan["estudo"]
    seeds = sorted({r["semente"] for r in individual})
    recommended = [stem for stem, (_, select) in delivered.items() if select]
    lines = [f"# {study} · Gráficos revisados A07B", "",
             f"Dados registrados para {len(individual)} cenários/sementes. Sementes {seeds}.",
             "Os CSVs e as figuras originais foram preservados.", "",
             "## Figuras para o artigo", ""]
    lines.extend(f"- [{delivered[stem][0]} · {stem}](Selecionados/{stem}.png) "
                 f"([PDF](Selecionados/{stem}.pdf))" for stem in recommended)
    lines.extend(["", "## Alterações e leitura", ""])
    if study=="EC01":
        lines += ["As seis figuras de acurácia foram separadas por política. Pares de figuras têm escalas, "
                  "cores e estilos iguais. Os percentuais vêm das configurações gravadas.",
                  "Os contrastes emparelham a mesma semente. Reduções de passos e desperdício usam "
                  "(descarte − recuperação) / descarte. Diferenças de acurácia e descarte usam "
                  "recuperação − descarte em pontos percentuais. Vazão e tempo usam "
                  "(recuperação − descarte) / descarte. Positivo favorece acurácia, reduções e vazão; "
                  "negativo favorece taxa de descarte e tempo. Baseline zero deixa a variação relativa indefinida.", "",
                  "| Lentos (%) | Semente | Métrica | Variação |",
                  "|---:|---:|---|---:|"]
        lines.extend(f"| {r['valor']} | {r['semente']} | {r['metrica']} | {r['variacao']:+.2f} |"
                     for r in contrasts if r["variacao"] is not None)
    else:
        lines.append("As tendências de desempenho foram mantidas em linhas por parâmetro. A acurácia por tempo usa avaliações gravadas.")
    if study=="EC02":
        lines += ["O MRT geral mede chegada da atualização original até agregação ou descarte, entre as "
                  "atualizações originalmente recebidas e resolvidas. O tempo na fila mede apenas "
                  "pares entrada–saída concluídos. Entradas pendentes, caminhos diretos e descartes por fila cheia "
                  "ficam fora da média de espera. Uma atualização pode passar pela fila em mais de uma tentativa.",
                  "A mudança na composição dos desfechos e os tempos dos casos recuperados ajudam a explicar "
                  "por que a espera na fila e o MRT se movem em sentidos diferentes. Os registros permitem "
                  "decompor a média, sem isolar o efeito causal de cada etapa."]
    if study=="EC03":
        lines += ["Agregadas, descartadas e pendentes usam o mesmo denominador de atualizações originais "
                  "recebidas até o encerramento. As três classes são disjuntas e cobrem todos os recebimentos.",
                  "Uma queda no descarte precisa ser lida junto com as pendências. A fila sem vagas tem "
                  "utilização N/A. Sem saídas de fila, a espera média também é N/A."]
    lines += ["", "## Funcionamento da recuperação", "",
              "O fluxo conta IDs distintos no primeiro envio e na primeira aprovação, e registra o desfecho "
              "final de cada ID. Falha definitiva significa descarte após pelo menos um envio. "
              "Rejeição de uma tentativa pode ser seguida de nova tentativa. Pendentes não são falhas. "
              "A efetividade é a proporção de IDs encaminhados que agregaram, incluindo pendentes no denominador.",
              "O fluxo detalhado usa o menor valor testado com reprocessamento observado"
              + (f" ({reference})." if reference is not None else ", indisponível nesta execução."),
              "Na distância cosseno, antes e depois usam a mesma versão global vigente para cada decisão inicial. "
              "O limiar Recent é a distância média das referências elegíveis nessa versão. "
              "Versão, distâncias pareadas e limiar efetivo estão no [CSV de tentativas](Dados/Tentativas_Recent.csv), quando há decisões registradas. "
              "Referências individuais do conjunto Recent não foram registradas. "
              "O gráfico mostra médias por veredito, parâmetro e semente.",
              "O intervalo de reprocessamento na linha do tempo vai do envio ao retorno observado pelo servidor."]
    if sample:
        case, zoom = sample
        lines.append(f"Caso ampliado de {case}, atualização `{zoom[-1]['id']}`, tentativa {zoom[-1]['tentativa']}.")
    elif "linha_do_tempo_ampliada" not in delivered:
        lines.append("Nenhum caso com a sequência completa de eventos exigida foi encontrado.")

    if diagnostics:
        lines += ["", "[Diagnóstico por cenário, com as populações do MRT e o número de saídas da fila](Dados/Diagnostico_Recuperacao.csv)."]
        lines += ["", "| Parâmetro | Semente | Enviadas | Aprovadas | Agregadas | Falhas definitivas | "
                  "Pendentes enviadas | Pendentes recebidas | Espera (s) | MRT (s) |",
                  "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for r in diagnostics:
            wait = f"{r['espera_media']:.2f}" if r["espera_media"] is not None else "N/A"
            lines.append(f"| {r['valor']} | {r['semente']} | {r['encaminhadas']} | {r['aprovadas']} | {r['agregadas']} | "
                         f"{r['falhas']} | {r['pendentes_encaminhadas']} | {r['pendentes']} | {wait} | {r['mrt']:.2f} |")
    lines += ["", "## Limitações", "",
              "A avaliação do aprendizado usa pontos observados. Com múltiplas sementes, a comparação por "
              "tempo e trabalho carrega a última avaliação apenas no suporte comum e usa desvio padrão amostral."
              if len(seeds)>1 else "O estudo usa uma semente e os resultados são preliminares, sem faixa de incerteza.",
              "", "## Figuras complementares", ""]
    lines.extend(f"- [{label} · {stem}](Graficos/{stem}.png)" for stem,(label,selected) in delivered.items() if not selected)
    (folder/"Relatorio.md").write_text("\n".join(lines)+"\n", encoding="utf8")
