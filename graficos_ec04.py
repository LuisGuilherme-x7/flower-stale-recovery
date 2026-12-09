"""Evidências do EC04 derivadas da telemetria do Flower."""
from collections import Counter, defaultdict
from types import SimpleNamespace

import numpy as np

from estudos_a07 import ROOT, csvs_ok
from graficos_a07 import bands, draw, enrich
from graficos_a07b import outcome_records, timeline as zoom_plot
from pytorchexample.metrics import write_csv
from pytorchexample.plots import timeline
from pytorchexample.recovery import eligible


def cumulative(events, rounds, version):
    counts = Counter(int(version(row)) for row in events)
    total = 0
    points = []
    for v in range(rounds+1):
        total += counts[v]
        points.append(total)
    return points


def rejection_reasons(before, after, threshold, references):
    reasons = []
    if before == "" or after == "":
        reasons.append("distância indefinida")
    elif float(after) >= float(before):
        reasons.append("candidato não aproximou")
    if threshold == "":
        reasons.append("sem referências Recent elegíveis" if not references else "distância de referência Recent indefinida")
    elif after != "" and float(after) > float(threshold):
        reasons.append("acima do limiar Recent")
    return "; ".join(reasons)


def distances(events, attempts, window):
    used = {(row["id"],row["tentativa"]) for row in events
            if row["evento"]=="agregada" and row["recuperada"]=="True"}
    latest, references = {}, {}
    decisions = {"recuperacao_aceita","recuperacao_rejeitada","recuperacao_revalidada","recuperacao_retirada"}
    for row in events:
        if row["evento"]=="chegada":
            latest[row["origem"]] = (row["id"],int(row["versao_origem"]))
        elif row["evento"] in decisions:
            version = int(row["versao"])
            key = (row["id"],row["tentativa"],row["evento"],version)
            references[key] = [task for task,origin in latest.values()
                               if task!=row["id"] and eligible(version,origin,window)]
    rejected = {"recuperacao_rejeitada","recuperacao_retirada"}
    for row in attempts:
        before, after, threshold = (row[key] for key in ("antes","depois","limiar_recent"))
        key = (row["id"],row["tentativa"],row["decisao"],int(row["versao_global"]))
        cohort = references[key]
        yield dict(row, agregada=(row["id"],row["tentativa"]) in used,
                   n_referencias=len(cohort), referencias=" ".join(cohort),
                   motivo=rejection_reasons(before,after,threshold,cohort) if row["decisao"] in rejected else "")


def save_similarity(folder, attempts):
    import matplotlib.pyplot as plt

    pairs = [row for row in attempts if row["antes"]!="" and row["depois"]!=""]
    if not pairs:
        return False
    x = np.arange(1,len(pairs)+1)
    before = [float(r["antes"]) for r in pairs]
    after = [float(r["depois"]) for r in pairs]
    fig, ax = plt.subplots(figsize=(12,4.5), layout="constrained")
    ax.plot(x,before,color="#2563eb",ls="-",marker="o",ms=2.8,label="Antes")
    ax.plot(x,after,color="#c2410c",ls="--",marker="s",ms=2.8,label="Depois")
    effective = [i for i,r in enumerate(pairs) if r["agregada"]]
    ax.plot(x[effective],[after[i] for i in effective],ls="none",marker="D",ms=5,color="#15803d",
            label="Tentativa que agregou")
    ax.set(xlabel="Tentativas avaliáveis em ordem cronológica (quantidade)",
           ylabel="Distância cosseno (adimensional)")
    ax.grid(axis="y",alpha=.2)
    ax.legend()
    for ext in ("png","pdf"):
        target = folder/("Graficos" if ext=="png" else "Selecionados")
        fig.savefig(target/f"G04_Distancia_Cosseno.{ext}",dpi=300,facecolor="white")
    (folder/"Selecionados/G04_Distancia_Cosseno.png").write_bytes((folder/"Graficos/G04_Distancia_Cosseno.png").read_bytes())
    plt.close(fig)
    return True


def export_ec04(folder, plan, flags):
    for name in ("Dados","Graficos","Comparacao_Descarte","Linhas_do_Tempo","Selecionados"):
        (folder/name).mkdir(parents=True,exist_ok=True)
    learning = defaultdict(list)
    occupancy = defaultdict(list)
    references = defaultdict(dict)
    summary_rows, decision_rows = [], []
    for case in sorted(plan["casos"],key=lambda c:(c["value"],c["cfg"]["SEED"])):
        record = plan["resultados"].get(case["id"])
        if not record:
            continue
        cfg = case["cfg"]
        rows, events, clients, queue, total = csvs_ok(ROOT/record["path"], cfg)
        enrich(rows,events,queue,total,cfg)
        cutoff = float(total["tempo_s"])
        events = [row for row in events if float(row["tempo_s"])<=cutoff]
        _,_,pending,_,flow,attempts,zoom = outcome_records(events,queue,clients,cutoff)
        bad_names = {"recuperacao_revalidada","recuperacao_retirada"}
        decisions = list(distances(events,attempts + [
            dict(id=r["id"], tentativa=r["tentativa"], versao_global=int(r["versao"]), decisao=r["evento"],
                 antes=r["divergencia_original"], depois=r["divergencia_candidato"], limiar_recent=r["limiar_recent"])
            for r in events if r["evento"] in bad_names
        ],cfg["RECENT_WINDOW"]))
        attempts = [r for r in decisions if r["decisao"] not in bad_names]
        decision_rows.extend(dict(cenario=case["id"], ajudantes=case["value"], semente=cfg["SEED"], **r) for r in decisions)
        deployments = {r["mensagem"]:r for r in events if r["evento"]=="recuperacao_enviada"}
        finished = [deployments[r["mensagem"]] for r in clients if r["mensagem"] in deployments
                    and r["apos_encerramento"]!="True" and float(r["tempo_s"])<=cutoff]
        obsolete, discarded = {}, {}
        for row in events:
            if row["evento"]=="obsoleta":
                obsolete.setdefault(row["id"],row)
            elif row["evento"]=="descarte":
                discarded[row["id"]] = row
        rounds = cfg["NUM_ROUNDS"]
        versions = {r["mensagem"]: int(r["versao"]) for r in clients if r["mensagem"] in deployments}
        tracks = {
            "obsoletas": cumulative(obsolete.values(),rounds,lambda r:r["versao"]),
            "realizadas": cumulative(finished,rounds,lambda r:versions[r["mensagem"]]),
            "descartadas": cumulative(discarded.values(),rounds,lambda r:r["versao"]),
        }
        for idx,row in enumerate(rows):
            row.update({metric: y[idx] for metric,y in tracks.items()})
        if case["policy"]=="Recover":
            helpers = case["value"]
            label = f"{helpers} {'ajudante' if helpers==1 else 'ajudantes'}"
            learning[label].append(rows)
            queue_points = {0.0:0}
            for row in queue:
                if float(row["tempo_s"])<=cutoff:
                    queue_points[float(row["tempo_s"])] = int(row["ocupacao"])
            queue_points[cutoff] = list(queue_points.values())[-1]
            occupancy[label].append([dict(tempo_s=t,ocupacao=n) for t,n in sorted(queue_points.items())])
        if case["referencia"]:
            references[cfg["SEED"]][case["policy"]] = (case,rows,events,clients,cutoff,flow,attempts,zoom,pending)
        comparable = [r for r in attempts if r["antes"]!="" and r["depois"]!=""]
        summary_rows.append(dict(cenario=case["id"], politica=case["policy"], semente=cfg["SEED"],
                                 ajudantes=case["value"], origem=record["origem"], obsoletas=len(obsolete),
                                 encaminhadas=len(flow["Encaminhadas"]), envios=len(deployments), realizadas=len(finished),
                                 avaliaveis=len(comparable), aproximaram=sum(float(r["depois"])<float(r["antes"]) for r in comparable),
                                 aprovadas=len(flow["Aprovadas pelo Recent"]), agregadas=len(flow["Recuperadas e agregadas"]),
                                 descarte_confirmado=len(discarded), falhas_definitivas=len(flow["Falha definitiva"]),
                                 pendentes_recebidas=len(pending), pendentes_encaminhadas=len(pending & flow["Encaminhadas"].keys()),
                                 passos_recuperacao=total["passos_recuperacao"], desperdicio=total["passos_desperdicados"],
                                 acuracia=total["acuracia"]))
    if not summary_rows:
        raise ValueError("Nenhum cenário válido disponível para EC04.")
    write_csv(folder/"Dados/Resumo_EC04.csv",summary_rows)
    if decision_rows:
        write_csv(folder/"Dados/Decisoes_Recent.csv",decision_rows)
    selected = []
    specifications = [
        ("PLOT_STALE_UPDATES","G01_Atualizacoes_Obsoletas","obsoletas","Atualizações obsoletas distintas (quantidade)"),
        ("PLOT_RECOVERY_ATTEMPTS","G02_Reprocessamentos_Realizados","realizadas","Tentativas concluídas (quantidade)"),
        ("PLOT_EFFECTIVE_RECOVERIES","G03_Recuperacoes_Agregadas","recuperadas","Recuperações agregadas (quantidade)"),
        ("PLOT_WASTED_WORK","G06_Trabalho_Desperdicado","desperdicio","Trabalho desperdiçado (passos)"),
        ("PLOT_ACCURACY","G07_Acuracia","acuracia","Acurácia (%)"),
    ]
    for flag,stem,metric,label in specifications:
        if flags.get(flag):
            choose = metric in {"recuperadas","desperdicio"}
            if draw(folder,stem,bands(learning,"agregacao",metric),"Agregações (quantidade)",label,choose,
                    step=metric!="acuracia")[0] and choose:
                selected.append(stem)
    if flags.get("PLOT_QUEUE_OCCUPANCY"):
        capacity = plan["casos"][0]["cfg"]["QUEUE_CAPACITY"]
        draw(folder,"G05_Ocupacao_da_Fila",bands(occupancy,"tempo_s","ocupacao",observed_only=True),
             "Tempo (s)","Atualizações na fila (quantidade)",False,step=True,reference=capacity)
    seeds = sorted(seed for seed,policies in references.items() if "Recover" in policies)
    if seeds:
        ref = references[seeds[0]]["Recover"]
        if flags.get("PLOT_RECOVERY_SIMILARITY") and save_similarity(folder,ref[6]):
            selected.append("G04_Distancia_Cosseno")
        if flags.get("PLOT_RECOVERY_FLOW"):
            runs = defaultdict(list)
            for seed in seeds:
                case,_,_,_,_,flow,_,_,_ = references[seed]["Recover"]
                rounds = case["cfg"]["NUM_ROUNDS"]
                for label, subset in flow.items():
                    result = cumulative(subset.values(),rounds,lambda r:r["versao_resultante"] or r["versao"])
                    runs[label].append([dict(agregacao=v,quantidade=y) for v,y in enumerate(result)])
            if draw(folder,"G08_Fluxo_da_Recuperacao",bands(runs,"agregacao","quantidade"),
                    "Agregações (quantidade)","Atualizações distintas (quantidade)",True,step=True)[0]:
                selected.append("G08_Fluxo_da_Recuperacao")
        export_timelines(folder,ref,flags)
    compared = comparison(folder,references)
    write_report(folder,summary_rows,selected,compared,seeds)


def export_timelines(folder, reference, flags):
    case,_,events,clients,cutoff,_,_,zoom,_ = reference
    target = folder/"Linhas_do_Tempo"
    if flags.get("PLOT_TIMELINE"):
        plot_events = []
        for row in events:
            if row["evento"] not in {"agregada","descarte","treino_enviado","recuperacao_enviada","falha_tecnica"}:
                continue
            converted = dict(row,tempo_s=float(row["tempo_s"]),recuperada=row["recuperada"]=="True")
            for k in ("origem","ajudante","versao_resultante"):
                converted[k] = int(row[k]) if row[k] else None
            plot_events.append(converted)
        plot_clients = [dict(r,tempo_s=float(r["tempo_s"])) for r in clients]
        timeline(target,case["cfg"],SimpleNamespace(events=plot_events,clients=plot_clients,stop=cutoff),
                 show_discards=True)
    if flags.get("PLOT_RECOVERY_TIMELINE") and zoom:
        zoom_plot(folder,zoom,details=True)
        (folder/"Graficos/linha_do_tempo_ampliada.png").replace(target/"G09_Caso_Ampliado.png")
        trace,entry,leave,dispatch,reply,approval,aggregation = zoom
        train = next(r for r in clients if r["mensagem"]==trace["treino_enviado"]["id"])
        stages = [
            ("Despacho do treino",trace["treino_enviado"]),("Resposta normal",train),
            ("Chegada",trace["chegada"]),("Obsolescência",trace["obsoleta"]),
            ("Fila: entrada",entry),("Fila: saída",leave),
            ("Despacho ao ajudante",dispatch),("Resposta da recuperação",reply),
            ("Aprovação Recent",approval),("Revalidação",trace["recuperacao_revalidada"]),
            ("Agregação",aggregation),
        ]
        write_csv(folder/"Dados/Rastreio_G09.csv",[
            dict(r,etapa=stage,id_original=aggregation["id"]) for stage,r in stages
        ])


def comparison(folder, references):
    matched = [(seed,policies) for seed,policies in sorted(references.items())
               if {"Recover","Discard"} <= policies.keys()]
    if not matched:
        return []
    series = {label:[policies[policy][1] for _,policies in matched]
              for policy,label in (("Discard","Descarte"),("Recover","Recuperação"))}
    destination = folder/"Comparacao_Descarte"
    for stem,metric,label in (("C01_Acuracia","acuracia","Acurácia (%)"),
                              ("C02_Trabalho_Desperdicado","desperdicio","Trabalho desperdiçado (passos)"),
                              ("C03_Atualizacoes_Descartadas","descartadas","Descartes (atualizações)")):
        draw(folder,stem,bands(series,"agregacao",metric),"Agregações (quantidade)",label,False,
             step=metric!="acuracia",destination=destination)
    return [seed for seed,_ in matched]


def write_report(folder,rows,selected,compared,seeds):
    text = ["# EC04 · Funcionamento da arquitetura semissíncrona", "",
            "Resultados calculados a partir dos eventos do servidor, clientes e fila. "
            "Os caminhos e as configurações efetivas estão em [config.json](config.json).", "",
            "| Política | Ajudantes de referência | Semente | Obsoletas | Encaminhadas | Tentativas concluídas / enviadas | "
            "Aproximaram / avaliáveis | Aprovadas | Agregadas após recuperação | Pendentes encaminhadas | "
            "Passos de recuperação | Passos desperdiçados | Acurácia final (%) |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        text.append(f"| {r['politica']} | {r['ajudantes']} | {r['semente']} | {r['obsoletas']} | {r['encaminhadas']} | "
                    f"{r['realizadas']} / {r['envios']} | {r['aproximaram']} / {r['avaliaveis']} | {r['aprovadas']} | "
                    f"{r['agregadas']} | {r['pendentes_encaminhadas']} | {r['passos_recuperacao']} | "
                    f"{r['desperdicio']} | {float(r['acuracia']):.2f} |")
    text += ["", "Tentativas concluídas são respostas do ajudante recebidas até o corte. "
             "Encaminhamento e aprovação contam IDs distintos. Pendências ficam fora das perdas definitivas. "
             "Os passos desperdiçados excluem pendências e drenagem. A conservação dos IDs e dos passos foi validada.",
             "A ocupação mantém o último estado registrado entre eventos. Cada linha é encerrada no próprio corte "
             "quando há uma semente. Com várias sementes, as faixas mostram desvio padrão amostral no suporte comum.",
             "As razões Recent foram derivadas dos valores registrados. O conjunto de referências elegíveis foi "
             "reconstituído pela última chegada de cada cliente, na versão da decisão e com a janela Recent efetiva. "
             "Proximidade cosseno descreve o modelo em relação à versão comparada e não demonstra ganho de acurácia por si só."]
    if seeds:
        text += ["", f"A distância por tentativa e os rastreios de um caso usam a semente {seeds[0]} da referência.",
                 "Os clientes registram `training_seconds` para o treino, `artificial_seconds` para o atraso artificial "
                 "e `tempo_servidor_s` para o intervalo de despacho a resposta. O recebimento pelos clientes "
                 "não tem timestamp próprio. A linha do tempo mostra o despacho observado pelo servidor."]
    if compared:
        text += ["", f"Comparação pareada disponível para as sementes {compared}. Figuras C01 a C03 em `Comparacao_Descarte`."]
        for seed in compared:
            a = next(r for r in rows if r["semente"]==seed and r["politica"]=="Discard")
            b = next(r for r in rows if r["semente"]==seed and r["politica"]=="Recover" and r["ajudantes"]==a["ajudantes"])
            text.append(f"- Semente {seed}: {float(b['acuracia'])-float(a['acuracia']):+.2f} p.p. de acurácia, "
                        f"{int(a['desperdicio'])-int(b['desperdicio']):+d} passos desperdiçados evitados e "
                        f"{a['descarte_confirmado']-b['descarte_confirmado']:+d} descartes a menos.")
    else:
        text += ["", "A referência equivalente de Descarte ainda não consta nesta execução. "
                 "Os cenários Recover mostram efeitos do número de ajudantes entre si."]
    if len({r["semente"] for r in rows})==1:
        text += ["", "Resultados preliminares de uma semente."]
    text += ["", "## Figuras selecionadas", ""]
    text.extend(f"- [{stem}](Selecionados/{stem}.png) ([PDF](Selecionados/{stem}.pdf))" for stem in selected)
    (folder/"Relatorio.md").write_text("\n".join(text)+"\n",encoding="utf8")
