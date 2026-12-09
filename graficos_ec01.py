"""Comparação visual pareada do EC01 a partir das execuções salvas."""
from collections import defaultdict
from csv import Error as CsvError
from pathlib import Path
from shutil import copy2
from statistics import mean
from zipfile import ZIP_DEFLATED, ZipFile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from estudos_a07 import RESULTS, ROOT, csvs_ok, digest, get_json
from graficos_a07 import bands, enrich, number
from graficos_a07b import outcome_records, points, timeline as plot_zoom
from pytorchexample.metrics import write_csv
from pytorchexample.plots import timeline as plot_full
from types import SimpleNamespace

POLICIES = {"Discard":"Descarte","Recover":"Recuperação"}
SELECTED = {"G02_Ganho_Acuracia","G03_Desperdicio","G04_Reducao_Desperdicio","G07_Recuperacoes_Acumuladas"}


def load_runs(plan):
    cases = plan["casos"]
    data = defaultdict(dict)
    for case in cases:
        entry = plan["resultados"][case["id"]]
        path = (ROOT/entry["path"]).resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError("Referência de dados fora do projeto.")
        cfg = case["cfg"]
        rows,events,clients,queue,summary = csvs_ok(path,cfg)
        enrich(rows,events,queue,summary,cfg)
        group = data[case["value"],cfg["SEED"]]
        if case["policy"] in group:
            raise ValueError("Há resultados duplicados para percentual, política e semente.")
        group[case["policy"]] = (cfg,rows,events,clients,queue,summary,entry)
    if not data or len({value for value,_ in data})>4 or any(set(g)!=POLICIES.keys() for g in data.values()):
        raise ValueError("O EC01 requer pares completos das duas políticas e até quatro percentuais.")
    # A matriz anterior já valida a configuração por cenário. Confira também os pares.
    for policy in data.values():
        a,b = (policy[key][0] for key in POLICIES)
        ignored = {"label","ENABLE_RECOVERY","HELPER_PARTITIONS"}
        if {k:v for k,v in a.items() if k not in ignored}!={k:v for k,v in b.items() if k not in ignored}:
            raise ValueError("Políticas com configurações científicas incompatíveis.")
    return data


def replot_latest(dataset, requested, flags):
    candidates = [ROOT/Path(requested)] if requested else sorted(
        (RESULTS/dataset/"EC01").glob("Execucao_*"), reverse=True)
    for folder in candidates:
        plan = get_json(folder/"config.json",{})
        if plan.get("estado")!="completa" or plan.get("estudo")!="EC01" or any(
            c["cfg"].get("DATASET","CIFAR10")!=dataset for c in plan["casos"]
        ):
            continue
        try:
            data = load_runs(plan)
        except (ValueError,OSError,KeyError,IndexError,CsvError):
            if requested:
                raise
            continue
        output = export_ec01(folder,plan,flags,data=data)
        print(f"Gráficos revisados em {output}",flush=True)
        return output
    raise ValueError(f"Nenhuma execução completa e válida do EC01 encontrada para {dataset}.")


def paired_curves(data):
    gains, reductions, records = defaultdict(lambda:defaultdict(list)), defaultdict(lambda:defaultdict(list)), []
    for (value,seed),pair in sorted(data.items()):
        label = f"{value:g}%"
        discard = {int(r["agregacao"]):r for r in pair["Discard"][1]}
        recover = {int(r["agregacao"]):r for r in pair["Recover"][1]}
        for v in sorted(discard.keys() & recover.keys()):
            a,b = discard[v],recover[v]
            acc_a,acc_b = number(a,"acuracia"),number(b,"acuracia")
            gain = acc_b-acc_a if acc_a is not None and acc_b is not None else None
            if gain is not None:
                gains[label][v].append(gain)
            loss_a,loss_b = int(a["passos_desperdicados"]),int(b["passos_desperdicados"])
            reduction = 100*(loss_a-loss_b)/loss_a if loss_a else None
            reductions[label][v].append(reduction)
            records.append(dict(lentos_pct=value,semente=seed,agregacao=v,
                                ganho_acuracia_pp=gain,reducao_desperdicio_pct=reduction if reduction is not None else "N/A"))
    return points(gains),points(reductions),records


def chart(folder,stem,data,xlabel,ylabel,*,ticks=None,bounds=None,zero=False,step=False):
    if not data:
        return []
    fig,ax = plt.subplots(figsize=(8.4,4.5),layout="constrained")
    for idx,(label,(x,y,sd,_)) in enumerate(data.items()):
        color = {"Descarte":"#1f77b4","Recuperação":"#ff7f0e"}.get(
            label, ("#1f77b4","#ff7f0e","#2ca02c","#d62728")[idx])
        style = "-" if label=="Descarte" else "--" if label=="Recuperação" else ("-","--",":","-.")[idx]
        marker = "o" if label=="Descarte" else "s" if label=="Recuperação" else "os^D"[idx]
        ax.plot(x,y,label=label,color=color,ls=style,marker=marker,ms=4,
                markevery=max(1,len(x)//12),drawstyle="steps-post" if step else "default")
        if sd is not None:
            ax.fill_between(x,y-sd,y+sd,color=color,alpha=.15,step="post" if step else None)
    if ticks is not None:
        ax.set_xticks(ticks,[f"{v:g}" for v in ticks])
    if zero:
        ax.axhline(0,color="#64748b",lw=.8)
        lo,hi = ax.get_ylim()
        margin = max(bounds[1], abs(lo), abs(hi))
        ax.set_ylim(-margin,margin)
    elif bounds is not None:
        ax.set_ylim(*bounds)
    ax.set(xlabel=xlabel,ylabel=ylabel)
    ax.grid(axis="y",alpha=.18)
    ax.legend()
    destinations = [folder/f"{stem}.png"]
    if stem in SELECTED:
        destinations.extend(folder/"Selecionados"/f"{stem}.{ext}" for ext in ("png","pdf"))
    for path in destinations:
        fig.savefig(path,dpi=300,facecolor="white")
    plt.close(fig)
    return destinations


def timelines(execution,out,data,flags):
    candidates = [pair["Recover"] for _,pair in sorted(data.items())]
    if not (flags.get("PLOT_TIMELINE") or flags.get("PLOT_RECOVERY_TIMELINE")):
        return [],None,None
    chosen = candidates[0]
    zoom = None
    for run in candidates if flags.get("PLOT_RECOVERY_TIMELINE") else []:
        _,_,events,clients,queue,s,_ = run
        result = outcome_records(events,queue,clients,float(s["tempo_s"]))[-1]
        if result:
            chosen,zoom = run,result
            break
    cfg,_,events,clients,_,summary,entry = chosen
    output = []
    if flags.get("PLOT_TIMELINE"):
        dst = out/"Linha_do_Tempo_Completa.png"
        raw = ROOT/entry["path"]/"Graficos/Linha_do_Tempo.png"
        cache = execution.parent.parent/"Linhas_do_Tempo_Compartilhadas"/digest(entry["path"])/"Linha_do_Tempo.png"
        original = next((path for path in (raw,cache) if path.is_file()),None)
        if not dst.exists() and original:
            copy2(original,dst)
        if not dst.exists():
            events_plot = []
            for r in events:
                if r["evento"] not in {"agregada","treino_enviado","recuperacao_enviada","descarte","falha_tecnica"}:
                    continue
                item = dict(r,tempo_s=float(r["tempo_s"]),recuperada=r["recuperada"]=="True")
                for k in ("origem","ajudante","versao_resultante"):
                    item[k] = int(r[k]) if r[k] else None
                events_plot.append(item)
            obs = SimpleNamespace(events=events_plot,clients=[dict(r,tempo_s=float(r["tempo_s"])) for r in clients],
                                  stop=float(summary["tempo_s"]))
            plot_full(out,cfg,obs,show_discards=True)
            (out/"Linha_do_Tempo.png").replace(dst)
        output.append(dst)
    if flags.get("PLOT_RECOVERY_TIMELINE"):
        dst = out/"Linha_do_Tempo_Ampliada.png"
        if not dst.exists() and (execution/"Graficos/linha_do_tempo_ampliada.png").is_file():
            copy2(execution/"Graficos/linha_do_tempo_ampliada.png",dst)
        if not dst.exists() and zoom:
            (out/"Graficos").mkdir(exist_ok=True)
            plot_zoom(out,zoom,details=True)
            (out/"Graficos/linha_do_tempo_ampliada.png").replace(dst)
            (out/"Graficos").rmdir()
        if dst.is_file():
            output.append(dst)
    return output,cfg,zoom


def export_ec01(execution,plan,flags,*,data=None):
    data = load_runs(plan) if data is None else data
    out = execution/"Graficos_Revisados"
    (out/"Selecionados").mkdir(parents=True,exist_ok=True)
    ticks = sorted({value for value,_ in data})
    final = defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    learning = defaultdict(lambda:defaultdict(list))
    distances = defaultdict(lambda:defaultdict(list))
    details, recovery, flow = [], defaultdict(list), defaultdict(list)
    for (value,seed),pair in sorted(data.items()):
        for policy,label in POLICIES.items():
            cfg,rows,events,clients,queue,summary,entry = pair[policy]
            end = float(summary["tempo_s"])
            loss = int(summary["passos_desperdicados"])
            work = int(summary["passos_normais"])+int(summary["passos_recuperacao"])
            falls = int(summary["descartadas"])
            attempts = []
            learning[policy][f"{value:g}%"].append(rows)
            if policy=="Recover":
                *_,stages,attempts,_ = outcome_records(events,queue,clients,end)
                recovery[f"{value:g}%"].append(rows)
                if value == ticks[0]:
                    for stage,items in stages.items():
                        flow[stage].append([dict(agregacao=v,total=sum(
                            int(r["versao_resultante"] or r["versao"])<=v for r in items.values()))
                            for v in range(cfg["NUM_ROUNDS"]+1)])
            counts = []
            for verdict,name in (("recuperacao_aceita","aprovadas"),("recuperacao_rejeitada","rejeitadas")):
                valid = [r for r in attempts if r["decisao"]==verdict and r["antes"]!="" and r["depois"]!=""]
                counts.append((len(valid),sum(r["decisao"]==verdict for r in attempts)))
                if policy=="Recover":
                    for field,display in (("antes","Antes"),("depois","Depois")):
                        distances[f"{display} · {name}"][value].append(mean(float(r[field]) for r in valid) if valid else None)
            metrics = dict(acuracia=number(summary,"acuracia"),desperdicio=loss,trabalho=work,
                           descarte=number(summary,"drop"),mrt=number(summary,"mrt"),
                           vazao=number(summary,"vazao_contribuicoes"),
                           fila=number(summary,"utilizacao_media") if policy=="Recover" and cfg["QUEUE_CAPACITY"] else None,
                           espera=number(rows[-1],"espera_fila"))
            for metric,y in metrics.items():
                final[metric][label][value].append(y)
            details.append(dict(valor=value,semente=seed,politica=label,pendentes=int(summary["pendentes_recebidas"]),
                                pendentes_sem_chegada=int(summary["tarefas_sem_chegada_pendentes"]),
                                origem=entry["origem"],tentativas=counts,descartes=falls,**metrics))
    gains,reductions,paired = paired_curves(data)
    write_csv(out/"Contrastes_Pareados.csv",paired)
    x_percent,x_rounds = "Clientes lentos (%)","Agregações globais (quantidade)"
    specs = [
        ("PLOT_FINAL_ACCURACY","G01_Acuracia_Final",points(final["acuracia"]),x_percent,"Acurácia final (%)",dict(ticks=ticks,bounds=(0,100))),
        ("PLOT_ACCURACY_GAIN","G02_Ganho_Acuracia",gains,x_rounds,"Ganho de acurácia (p.p.)",dict(zero=True,bounds=(-10,10))),
        ("PLOT_WASTED_WORK","G03_Desperdicio",points(final["desperdicio"]),x_percent,"Trabalho desperdiçado (passos)",dict(ticks=ticks,bounds=(0,None))),
        ("PLOT_WASTE_REDUCTION","G04_Reducao_Desperdicio",reductions,x_rounds,"Redução do desperdício (%)",dict(zero=True,bounds=(-20,20))),
        ("PLOT_COMPUTATIONAL_WORK","G05_Trabalho_Total",points(final["trabalho"]),x_percent,"Trabalho computacional (passos)",dict(ticks=ticks,bounds=(0,None))),
        ("PLOT_DROP","G06_Descarte",points(final["descarte"]),x_percent,"Atualizações descartadas (%)",dict(ticks=ticks,bounds=(0,100))),
        ("PLOT_EFFECTIVE_RECOVERIES","G07_Recuperacoes_Acumuladas",bands(recovery,"agregacao","recuperadas"),x_rounds,"Recuperações agregadas (quantidade)",dict(step=True,bounds=(0,None))),
        ("PLOT_RECOVERY_SIMILARITY","G08_Distancia_Cosseno",points(distances),x_percent,"Distância cosseno (adimensional)",dict(ticks=ticks,bounds=(0,None))),
        ("PLOT_MRT","G09_MRT",points(final["mrt"]),x_percent,"Tempo médio de resposta (s)",dict(ticks=ticks,bounds=(0,None))),
        ("PLOT_THROUGHPUT","G10_Vazao",points(final["vazao"]),x_percent,"Atualizações agregadas por segundo (atualizações/s)",dict(ticks=ticks,bounds=(0,None))),
        ("PLOT_QUEUE_UTILIZATION","Utilizacao_Fila",points(final["fila"]),x_percent,"Utilização média da fila (%)",dict(ticks=ticks,bounds=(0,100))),
        ("PLOT_QUEUE_WAITING_TIME","Espera_Fila",points(final["espera"]),x_percent,"Tempo médio de espera (s)",dict(ticks=ticks,bounds=(0,None))),
        ("PLOT_RECOVERY_FLOW","Fluxo_Recuperacao",bands(flow,"agregacao","total"),x_rounds,"Atualizações distintas (quantidade)",dict(step=True)),
    ]
    for key,axis,label in (("ACCURACY","agregacao",x_rounds),("ACCURACY_TIME","tempo_s","Tempo (s)"),
                           ("ACCURACY_WORK","passos","Trabalho computacional (passos)"),
                           ("COMMUNICATION","agregacao",x_rounds)):
        for policy,tag in POLICIES.items():
            metric,y = ("mb","Comunicação (MB)") if key=="COMMUNICATION" else ("acuracia","Acurácia (%)")
            specs.append(("PLOT_"+key,key+"_"+policy,bands(learning[policy],axis,metric,observed_only=True),
                          label,y,dict(bounds=(0,None) if metric=="mb" else (0,100),step=axis!="agregacao")))
    included,missing,files = [],[],[]
    for flag,stem,series,x,y,options in specs:
        if not flags.get(flag):
            continue
        paths = chart(out,stem,series,x,y,**options)
        if paths:
            files.extend(path for path in paths if path.parent==out or path.suffix==".pdf")
            included.append(stem)
        else:
            missing.append(stem)
    images,cfg,zoom = timelines(execution,out,data,flags)
    files.extend(images)
    report = out/"Relatorio.md"
    write_report(report,execution,data,details,paired,included,missing,images,cfg,zoom)
    files.append(report)
    with ZipFile(execution/"Graficos_Revisados_EC01.zip","w",ZIP_DEFLATED,compresslevel=9) as archive:
        for path in files:
            archive.write(path,path.relative_to(execution))
    return out


def write_report(path,execution,data,details,paired,included,missing,images,timeline_cfg,zoom):
    cfg = next(iter(data.values()))["Recover"][0]
    seeds = sorted({seed for _,seed in data})
    lines = ["# EC01 · Descarte e recuperação", "",
             f"Origem dos resultados: `{execution.name}`. Sementes {seeds}. "
             f"`{cfg.get('DATASET','CIFAR10')}`, {cfg['NUM_CLIENTS']} clientes, {cfg['NUM_ROUNDS']} agregações, quorum "
             f"{cfg['AGGREGATION_SIZE']}, {cfg['DATA_DISTRIBUTION']} Dirichlet {cfg['DIRICHLET_ALPHA']}, SGD com taxa "
             f"{cfg['LEARNING_RATE']} e momentum {cfg['MOMENTUM']}, avaliação a cada {cfg['EVALUATION_INTERVAL']} agregações, "
             f"{cfg['NUM_HELPERS']} ajudantes e {cfg['QUEUE_CAPACITY']} vagas. Configuração em [config.json](../config.json).",
             "", "| Lentos (%) | Semente | Política | Acurácia (%) | Desperdício | Passos totais | Descarte (%) | Pendentes recebidas / sem chegada | MRT (s) | Vazão (atualizações/s) |",
             "|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|"]
    def fmt(value):
        return "N/A" if value is None else f"{value:.2f}"
    for r in details:
        lines.append(f"| {r['valor']} | {r['semente']} | {r['politica']} | {fmt(r['acuracia'])} | {r['desperdicio']} | "
                     f"{r['trabalho']} | {fmt(r['descarte'])} | {r['pendentes']} / {r['pendentes_sem_chegada']} | "
                     f"{fmt(r['mrt'])} | {fmt(r['vazao'])} |")
    interpretations = [
        "G01 compara a acurácia final efetivamente registrada nas duas políticas.",
        "G02 mostra Recuperação menos Descarte em pontos percentuais. Positivo favorece Recuperação.",
        "G03 compara passos desperdiçados confirmados. Pendências e drenagem ficam fora.",
        "G04 mostra a redução percentual pareada até cada agregação. Positivo favorece Recuperação. Com desperdício zero em Descarte, o resultado é N/A.",
        "G05 soma os passos normais e de recuperação na janela científica.",
        "G06 divide descartes por atualizações originais recebidas. As pendências têm colunas próprias.",
        "G07 usa somente agregações comprovadas por evento. Aprovação do Recent é uma etapa intermediária.",
        "G08 mantém os pares antes/depois calculados contra a mesma versão global, inclusive rejeições.",
        "G09 usa o MRT original, da chegada até a agregação ou o descarte das atualizações resolvidas.",
        "G10 divide o número de contribuições agregadas pelo tempo até o encerramento. A vazão de chegada é outra métrica.",
    ]
    lines += ["","## Leitura das figuras",""]
    lines.extend(f"- [{stem}]({stem}.png). {interpretations[int(stem[1:3])-1]}"
                 for stem in included if stem.startswith("G") and stem[1:3].isdigit())
    preferred = [stem for stem in included if stem in SELECTED]
    if preferred:
        lines += ["","Para o artigo: "+", ".join(f"[{stem[:3]}](Selecionados/{stem}.pdf)" for stem in preferred)+"."]
    lines += ["", "Diferenças finais por percentual, calculadas dentro da mesma semente:"]
    for value in sorted({value for value,_ in data}):
        a = [r for r in paired if r["lentos_pct"]==value and r["agregacao"]==cfg["NUM_ROUNDS"]]
        gain = [r["ganho_acuracia_pp"] for r in a if r["ganho_acuracia_pp"] is not None]
        waste = [r["reducao_desperdicio_pct"] for r in a if r["reducao_desperdicio_pct"]!="N/A"]
        lines.append(f"- {value:g}% de lentos: acurácia {f'{mean(gain):+.2f} p.p.' if gain else 'N/A'} e "
                     f"redução do desperdício {f'{mean(waste):+.2f}%' if waste else 'N/A'}.")
    lines += ["", "Tentativas avaliáveis / registradas para G08, por percentual e semente:"]
    for r in details:
        if r["politica"]=="Recuperação":
            a,b = r["tentativas"]
            lines.append(f"- {r['valor']}%, semente {r['semente']}: aprovadas {a[0]}/{a[1]}, rejeitadas {b[0]}/{b[1]}.")
    if timeline_cfg:
        lines += ["",f"Linhas do tempo da Recuperação, semente {timeline_cfg['SEED']}, "
                  f"{timeline_cfg['EFFECTIVE_SLOW_PERCENTAGE']:g}% de lentos."]
        lines.extend(f"- [{p.stem}]({p.name})" for p in images)
        if zoom:
            lines.append(f"Atualização rastreada: `{zoom[-1]['id']}`.")
    if missing:
        lines += ["","Dados insuficientes para: "+", ".join(missing)+"."]
    lines += ["", "Com várias sementes, as curvas mostram médias e faixas de desvio padrão amostral. "
              "As diferenças são pareadas por semente; a acurácia usa somente avaliações observadas.",
              "Nesta campanha há uma única semente, portanto os resultados são preliminares." if len(seeds)==1 else ""]
    path.write_text("\n".join(lines)+"\n",encoding="utf8")
