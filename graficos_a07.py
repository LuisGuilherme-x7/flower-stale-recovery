"""Resume por cenário e gera os gráficos A07 dos CSVs existentes."""
from collections import Counter, defaultdict
import os
from statistics import mean, stdev
from types import SimpleNamespace

from estudos_a07 import COMPARATIVE, RESULTS, ROOT, STUDIES, POLICY_LABEL, csvs_ok, digest, get_json, settings
from pytorchexample.metrics import write_csv

METRICS = {
    "ACCURACY": ("acuracia","Acurácia (%)"),
    "ACCURACY_TIME": ("acuracia","Acurácia (%)"),
    "ACCURACY_WORK": ("acuracia","Acurácia (%)"),
    "LOSS": ("loss","Perda (adimensional)"),
    "COMPUTATIONAL_WORK": ("passos","Trabalho (passos)"),
    "WASTED_WORK": ("desperdicio","Trabalho desperdiçado (passos)"),
    "COMMUNICATION": ("mb","Comunicação (MB)"),
    "STALENESS": ("idade_agregada","Obsolescência agregada (versões)"),
    "THROUGHPUT": ("vazao","Vazão agregada (atualizações/s)"),
    "ROUND_RATE": ("vazao_agregacao","Taxa de agregação (agregações/s)"),
    "ROUND_TIME": ("tempo_agregacao","Tempo por agregação (s)"),
    "DROP": ("drop","Descarte (%)"),
    "QUEUE_UTILIZATION": ("utilizacao_media","Utilização média da fila (%)"),
    "QUEUE_WAITING_TIME": ("espera_fila","Espera média na fila (s)"),
    "MRT": ("mrt","Tempo médio de resposta (s)"),
    "EFFECTIVE_RECOVERIES": ("recuperadas","Recuperações agregadas"),
    "PARTICIPATION": ("origens","Clientes distintos participantes"),
    "AGGREGATION_BUFFER": ("buffer","Ocupação do buffer (atualizações)"),
}
AXES={"agregacao":"Agregações globais","tempo_s":"Tempo (s)","passos":"Trabalho computacional (passos)"}
SELECTED={
    COMPARATIVE: [(m, "serie") for m in ("ACCURACY", "ACCURACY_TIME", "ACCURACY_WORK", "LOSS")],
    "EC01": [("ACCURACY_TIME","serie"),("WASTED_WORK","parametro"),("DROP","parametro"),
             ("EFFECTIVE_RECOVERIES","parametro"),("THROUGHPUT","parametro")],
    "EC02": [(m,"parametro") for m in ("WASTED_WORK","EFFECTIVE_RECOVERIES","QUEUE_UTILIZATION","MRT")],
    "EC03": [(m,"parametro") for m in ("QUEUE_WAITING_TIME","DROP","EFFECTIVE_RECOVERIES","MRT")],
}


def number(row,key):
    value=row.get(key)
    return float(value) if value not in (None,"","N/A") else None


def enrich(rows, events, queue, summary, cfg):
    ag=sorted((e for e in events if e["evento"]=="agregada"),key=lambda e:int(e["versao_resultante"]))
    entries={}; waits=[]; total_wait=0.; previous=0.
    for row in queue:
        if float(row["tempo_s"])>float(summary["tempo_s"]): break
        if row["evento"]=="entrada":
            entries[row["id"]]=float(row["tempo_s"])
        elif row["evento"]=="saida" and row["id"] in entries:
            waits.append((float(row["tempo_s"]),float(row["tempo_s"])-entries.pop(row["id"])))
    count=Counter(); pos=recovered=jobs=0
    for row in rows:
        t=int(row["agregacao"]); sec=float(row["tempo_s"])
        while pos<len(ag) and int(ag[pos]["versao_resultante"])<=t:
            count[ag[pos]["origem"]]+=1
            recovered+=ag[pos]["recuperada"]=="True"
            pos+=1
        while jobs<len(waits) and waits[jobs][0]<=sec:
            total_wait+=waits[jobs][1]; jobs+=1
        work=int(row["passos_normais"])+int(row["passos_recuperacao"])
        row.update(passos=work,desperdicio=int(row["passos_desperdicados"]),
                   desperdicio_pct=100*int(row["passos_desperdicados"])/work if work else None,
                   mb=float(row["mb_normal"])+float(row["mb_recuperacao"]),
                   vazao=pos/sec if t and sec else None,tempo_agregacao=sec-previous if t else None,
                   recuperadas=recovered,origens=len(count),espera_fila=total_wait/jobs if jobs else None)
        previous=sec
        if not cfg["ENABLE_RECOVERY"] or not cfg["QUEUE_CAPACITY"]:
            row["utilizacao_media"]=None
    return Counter(count)


def grouped_data(plan):
    series=defaultdict(list); individual=[]; participation=[]
    for case in plan["casos"]:
        record=plan["resultados"].get(case["id"])
        if not record:
            continue
        path=(ROOT/record["path"]).resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError("Referência de resultados fora do projeto.")
        rows,events,clients,queue,summary=csvs_ok(path,case["cfg"])
        counts=enrich(rows,events,queue,summary,case["cfg"])
        tag=dict(id=case["id"],cenario=case["cfg"]["label"],valor=case["value"],politica=case["policy"],
                 semente=case["cfg"]["SEED"],origem=record["origem"],path=record["path"])
        combined=dict(summary,**rows[-1])
        for k in ("tempo_s","vazao_agregacao","utilizacao_media"):
            combined[k]=summary[k] if k!="utilizacao_media" or rows[-1][k] is not None else None
        combined["vazao"]=case["cfg"]["AGGREGATION_SIZE"]*case["cfg"]["NUM_ROUNDS"]/float(summary["tempo_s"])
        combined["tempo_agregacao"]=float(summary["tempo_s"])/case["cfg"]["NUM_ROUNDS"]
        values={metric:number(combined,metric) for metric,_ in METRICS.values()}
        values.update({k:number(combined,k) for k in ("tempo_s","desperdicio_pct","idade_chegada","passos_normais",
            "passos_recuperacao","passos_pendentes","passos_falhas","passos_pos_corte","exemplos_janela","avaliacao_total_s")})
        individual.append(dict(tag,**values))
        participation.extend(dict(tag,cliente=i,contribuicoes=counts[str(i)],lento=i in case["cfg"]["SLOW_PARTITIONS"],
             ajudante=i in case["cfg"]["HELPER_PARTITIONS"]) for i in range(case["cfg"]["NUM_CLIENTS"]))
        series[tag["cenario"]].append(rows)
    if not individual:
        raise ValueError("Nenhuma execução válida está referenciada neste estudo.")
    return series,individual,participation


def stats(individual):
    groups=defaultdict(list)
    for r in individual:
        groups[r["cenario"]].append(r)
    keys=sorted({k for k,_ in METRICS.values()}|{"tempo_s","desperdicio_pct","idade_chegada","passos_normais",
                "passos_recuperacao","passos_pendentes","passos_falhas","passos_pos_corte","exemplos_janela","avaliacao_total_s"})
    result=[]
    for label,rows in groups.items():
        for key in keys:
            values=[r[key] for r in rows if r[key] is not None]
            result.append(dict(cenario=label,valor=rows[0]["valor"],politica=rows[0]["politica"],metrica=key,
                               n=len(values),media=mean(values) if values else None,
                               dp=stdev(values) if len(values)>1 else None))
    return result


def bands(series, x, metric, *, observed_only=False):
    """Usa pontos comuns em versões e último valor observado no suporte comum dos demais eixos."""
    import numpy as np
    by={}
    for label,runs in series.items():
        arrays=[]
        for rows in runs:
            pairs=[(number(r,x),number(r,metric)) for r in rows if number(r,x) is not None and number(r,metric) is not None]
            if pairs:
                a,b=map(np.asarray,zip(*pairs))
                arrays.append((a,b))
        if arrays:
            by[label]=arrays
    if not by:
        return {}
    if observed_only and all(len(group) == 1 for group in by.values()):
        return {label: (a, b, None, 1) for label, [(a, b)] in by.items()}
    all_axes=[a for group in by.values() for a,_ in group]
    if x=="agregacao":
        coords=np.array(sorted(set.intersection(*(set(a) for a in all_axes))))
    else:
        lo=max(a[0] for a in all_axes); hi=min(a[-1] for a in all_axes)
        if lo>hi: return {}
        coords=np.unique(np.concatenate(([lo,hi],*[a[(a>=lo)&(a<=hi)] for a in all_axes])))
    if not len(coords): return {}
    out={}
    for label,arrays in by.items():
        observations=np.stack([b[np.searchsorted(a,coords,side="right")-1] for a,b in arrays])
        out[label]=(coords,observations.mean(axis=0),observations.std(axis=0,ddof=1) if len(arrays)>1 else None,len(arrays))
    return out


def draw(folder,stem,bands_for_plot,xlabel,ylabel,selected, *, discrete=False, step=False, limits=None, zero=False,
         legend="best", reference=None, destination=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from itertools import combinations

    if not bands_for_plot:
        return False,False
    close=False
    if not discrete:
        for (_, (x,y,*_)),(_, (other,vals,*_)) in combinations(bands_for_plot.items(),2):
            spread=max(float(np.ptp(np.hstack((y,vals)))),1e-12)
            if len(x)==len(other) and np.allclose(x,other) and np.mean(abs(y-vals)<=.02*spread)>=.8:
                close=True;break
    count=len(bands_for_plot)
    if count > 4:
        raise ValueError("Divida a figura em grupos de até quatro curvas.")
    fig,axes=plt.subplots((count+1)//2 if close else 1,2 if close else 1,squeeze=False,
                         figsize=(10,3*((count+1)//2)) if close else (8.4,4.6),
                         sharex=True,sharey=True,layout="constrained")
    for i,(label,(x,y,sd,n)) in enumerate(bands_for_plot.items()):
        ax=axes.flat[i] if close else axes.flat[0]
        color=plt.get_cmap("tab10")(i%10)
        ax.plot(x,y,color=color,ls=("-","--",":","-.")[i%4],marker="os^DvPx*"[i%8],ms=3.5,
                markevery=max(1,len(x)//12),lw=1.8,drawstyle="steps-post" if step else "default",
                label=f"{label} (n={n})" if n is not None else label)
        if sd is not None:
            ax.fill_between(x,y-sd,y+sd,alpha=.14,color=color,step="post" if step else None)
        if zero:
            ax.axhline(0, color="#64748b", lw=.8)
        if reference is not None:
            ax.axhline(reference, color="#64748b", lw=.9, ls=":", label=f"Capacidade ({reference} vagas)")
        if limits:
            ax.set(xlim=limits[0], ylim=limits[1])
        ax.set(xlabel=xlabel,ylabel=ylabel)
        ax.grid(axis="y",alpha=.2); ax.legend(fontsize=8,loc=legend)
    if close and count%2:
        axes.flat[-1].set_visible(False)
    target=destination or folder/("Selecionados" if selected else "Graficos")
    fig.savefig(target/(stem+".png"),dpi=300,facecolor="white")
    if selected:fig.savefig(target/(stem+".pdf"),facecolor="white")
    plt.close(fig)
    return True,close


def comparison_rows(path, cfg):
    rows, events, clients, queue, summary = csvs_ok(path, cfg)
    enrich(rows, events, queue, summary, cfg)
    measured = sorted(
        (float(job["tempo_s"]), int(job["samples"])) for job in clients
        if job["apos_encerramento"] == "False"
    )
    total_evaluation = samples = position = 0
    for row in rows:
        sec = float(row["tempo_s"])
        while position < len(measured) and measured[position][0] <= sec:
            samples += measured[position][1]
            position += 1
        total_evaluation += number(row, "evaluation_seconds") or 0
        rounds = int(row["agregacao"])
        row.update(contribuicoes=rounds * cfg["AGGREGATION_SIZE"], exemplos=samples,
                   avaliacao_total_s=total_evaluation, tempo_medio_s=sec / rounds if rounds else None)
    final = dict(rows[-1])
    final.update(tempo_s=summary["tempo_s"], exemplos=summary["exemplos_janela"],
                 avaliacao_total_s=summary["avaliacao_total_s"], desperdicio=summary["passos_desperdicados"],
                 passos=int(summary["passos_normais"]) + int(summary["passos_recuperacao"]),
                 desperdicio_pct=summary["proporcao_desperdicio"], vazao=summary["vazao_contribuicoes"],
                 drop=summary["drop"], mrt=summary["mrt"],
                 tempo_medio_s=float(summary["tempo_s"]) / cfg["NUM_ROUNDS"],
                 utilizacao_media=summary["utilizacao_media"] if cfg["ENABLE_RECOVERY"] and cfg["QUEUE_CAPACITY"] else None)
    return rows, final


def compare_a06b(folder, plan):
    audit = ROOT / "Auditorias/A06B_Ajuste_Final"
    configs = get_json(audit / "config.json", {}).get("tests", {})
    registry = get_json(audit / "execucoes.json", {})
    columns = {"acuracia": "Acurácia (%)", "tempo_s": "Tempo (s)",
               "tempo_medio_s": "Tempo/agregação (s)", "passos": "Passos",
               "exemplos": "Exemplos", "avaliacao_total_s": "Avaliação (s)",
               "desperdicio": "Passos desperdiçados", "desperdicio_pct": "Desperdício (%)",
               "vazao": "Contribuições/s", "drop": "Descarte (%)",
               "utilizacao_media": "Fila (%)", "mrt": "Resposta (s)"}
    records = []
    messages = []

    def percent(value):
        return f"{value:.2f}%" if value is not None else "N/A"

    for case in plan["casos"]:
        cfg = case["cfg"]
        policy = case["policy"]
        test = {"Discard": "T03", "Recover": "T04"}[policy]
        historical_cfg = configs.get(test, {})
        historical_path = registry.get(test, {}).get("path")
        current = plan["resultados"].get(case["id"])
        if not current:
            continue
        if not historical_path or not historical_cfg:
            messages.append(f"- Referência A06B {test} indisponível.")
            continue
        historical = settings(historical_cfg)
        expected = settings(cfg)
        differences = sorted(k for k in historical.keys() | expected.keys()
                             if k not in {"DATASET", "NUM_ROUNDS"} and historical.get(k) != expected.get(k))
        if differences or historical["DATASET"] != "CIFAR10" or historical["NUM_ROUNDS"] != 100:
            messages.append(f"- Caso {case['id']} sem referência compatível. Parâmetros divergentes: "
                            + ", ".join(differences or ["DATASET/NUM_ROUNDS"]) + ".")
            continue
        path = (ROOT / historical_path).resolve()
        if not path.is_relative_to(ROOT) or not (path / "config.json").is_file():
            messages.append(f"- Arquivos da referência A06B {test} indisponíveis.")
            continue

        fashion, fashion_final = comparison_rows(ROOT / current["path"], cfg)
        cifar, cifar_final = comparison_rows(path, historical_cfg)
        pairs = [("final", None, None, fashion_final, cifar_final)]
        if len(fashion) > 50 and len(cifar) > 50:
            pairs.append(("50 agregações", "agregacao", 50, fashion[50], cifar[50]))
        for budget in ("contribuicoes", "tempo_s", "passos"):
            evaluated = [[row for row in series if number(row, "acuracia") is not None]
                         for series in (fashion, cifar)]
            lower = max(number(series[0], budget) for series in evaluated)
            cap = min(number(series[-1], budget) for series in evaluated)
            if cap >= lower:
                a, b = (next(row for row in reversed(series) if number(row, budget) <= cap)
                        for series in evaluated)
                pairs.append(("orçamento comum", budget, cap, a, b))
        for cut, axis, budget, a, b in pairs:
            records.extend(dict(politica=POLICY_LABEL[policy], semente=cfg["SEED"], recorte=cut,
                                eixo=axis, limite=budget, agregacao_fashion=a["agregacao"],
                                agregacao_cifar=b["agregacao"], fonte_cifar=f"A06B {test}",
                                metrica=label, fashion=number(a, key), cifar=number(b, key))
                           for key, label in columns.items())

        cross = {"Fashion-MNIST": [fashion], "CIFAR-10 (A06B)": [cifar]}
        for axis in ("agregacao", "tempo_s", "passos"):
            draw(folder, f"A06B_{policy}_{axis}", bands(cross, axis, "acuracia"), AXES[axis],
                 "Acurácia (%)", False, step=axis != "agregacao")

    lines = ["## Comparação histórica com CIFAR-10", "",
             "Referência A06B com momentum 0,9 e semente 202. A comparação usa os registros existentes.",
             "As tarefas, as partições e os tamanhos dos modelos diferem. Uma vantagem em acurácia entre os datasets "
             "não permite atribuir superioridade à recuperação.", "",
             "Em 50 agregações, os indicadores são cumulativos até o registro da versão 50. O corte final de cada "
             "execução usa o resumo oficial e exclui a drenagem. O tempo médio usa tempo decorrido dividido por agregações.",
             "Em cada orçamento comum, usa-se a última avaliação observada até o limite em cada execução, sem interpolação. "
             "As agregações efetivamente usadas constam no CSV. Passos são uma medida de trabalho, sem equivalência em FLOPs.",
             "", *messages]
    if records:
        write_csv(folder / "Dados/Comparacao_A06B.csv", records)
        lines.extend(["", "[Tabela completa de métricas e orçamentos](Dados/Comparacao_A06B.csv)", "",
                      "| Política | Recorte | Fashion-MNIST | CIFAR-10 |",
                      "|---|---|---:|---:|"])
        for row in records:
            if row["metrica"] != "Acurácia (%)":
                continue
            cut = row["recorte"] if row["recorte"] != "orçamento comum" else f"Orçamento de {AXES.get(row['eixo'], 'contribuições').lower()}"
            if row["recorte"] == "final":
                cut = f"Final ({row['agregacao_fashion']} / {row['agregacao_cifar']} agregações)"
            lines.append(f"| {row['politica']} | {cut} | {percent(row['fashion'])} | {percent(row['cifar'])} |")
    return "\n".join(lines)


def export_study(folder,plan,flags):
    import numpy as np
    from pytorchexample.plots import timeline

    study=plan["estudo"]
    if study == "EC01" and "PLOT_FINAL_ACCURACY" in flags:
        from graficos_ec01 import export_ec01
        return export_ec01(folder,plan,flags)
    if study == "EC04":
        from graficos_ec04 import export_ec04
        return export_ec04(folder, plan, flags)
    if study in {"EC01", "EC02", "EC03"}:
        from graficos_a07b import export_revision
        return export_revision(folder, plan, flags)
    for d in ("Dados","Graficos","Selecionados","Linhas_do_Tempo"):
        (folder/d).mkdir(parents=True,exist_ok=True)
    series,individual,participation=grouped_data(plan)
    summary=stats(individual)
    write_csv(folder/"Dados/Resumo_Consolidado.csv",summary)
    write_csv(folder/"Dados/Resultados_por_Semente.csv",individual)
    write_csv(folder/"Dados/Participacoes.csv",participation)
    selected=[]; others=[]; overlapping=[]; unavailable=[]
    x_param=STUDIES[study][4]
    priorities=SELECTED[study]
    order=[*priorities,*[(key,"serie") for key in METRICS]]
    for key,kind in dict.fromkeys(order):
        if not flags.get("PLOT_"+key):
            continue
        metric,y=METRICS[key]
        highlight=(key,kind) in priorities and len(selected)<4
        if kind=="parametro":
            cohort=defaultdict(list)
            for row in summary:
                if row["metrica"]==metric and row["n"]:
                    cohort[row["politica"]].append(row)
            b={}
            for policy,rs in cohort.items():
                rs=sorted(rs,key=lambda r:r["valor"])
                b[POLICY_LABEL[policy]]=(np.array([r["valor"] for r in rs]),
                    np.array([r["media"] for r in rs]), np.array([r["dp"] if r["dp"] is not None else np.nan for r in rs])
                    if any(r["dp"] is not None for r in rs) else None,None)
            xlabel=x_param
        else:
            x={"ACCURACY_TIME":"tempo_s","ACCURACY_WORK":"passos",
               "THROUGHPUT":"tempo_s","QUEUE_UTILIZATION":"tempo_s"}.get(key,"agregacao")
            b=bands(series,x,metric,observed_only=metric in {"acuracia","loss"}); xlabel=AXES[x]
        stem=key+("_por_parametro" if kind=="parametro" else "")
        created,close=draw(folder,stem,b,xlabel,y,highlight,discrete=kind=="parametro",
                           step=kind=="serie" and x!="agregacao")
        if not created:
            unavailable.append(y);continue
        (selected if highlight else others).append((stem,y))
        if close: overlapping.append(y)
    if flags.get("PLOT_TIMELINE"):
        for case in plan["casos"]:
            record=plan["resultados"].get(case["id"])
            if not record: continue
            path=ROOT/record["path"]
            _,events,clients,_,overall=csvs_ok(path,case["cfg"])
            for row in events+clients:
                row["tempo_s"]=float(row["tempo_s"])
                for k in ("origem","ajudante","versao_resultante"):
                    if row.get(k) not in ("",None):row[k]=int(row[k])
                if "recuperada" in row:row["recuperada"]=row["recuperada"]=="True"
            obs=SimpleNamespace(events=events,clients=clients,stop=float(overall["tempo_s"]))
            source=path/"Graficos/Linha_do_Tempo.png"
            if not source.is_file():
                shared=RESULTS/case["cfg"].get("DATASET", "CIFAR10")/"Linhas_do_Tempo_Compartilhadas"/digest(record["path"])
                source=shared/"Linha_do_Tempo.png"
                if not source.is_file():
                    timeline(shared,case["cfg"],obs)
            dest=folder/"Linhas_do_Tempo"/case["id"]
            dest.mkdir(parents=True,exist_ok=True)
            try:
                os.link(source,dest/"Linha_do_Tempo.png")
            except OSError:
                link=os.path.relpath(source,dest).replace(os.sep,"/")
                (dest/"Linha_do_Tempo.md").write_text(f"[Linha do tempo original]({link})\n",encoding="utf8")
    main_metrics=("acuracia","loss","passos","desperdicio","desperdicio_pct","tempo_s","vazao","drop","mrt","utilizacao_media","recuperadas")
    lookup={(r["cenario"],r["metrica"]):r for r in summary}
    def cell(label,key):
        r=lookup[label,key]
        if not r["n"]: return "N/A"
        return f"{r['media']:.2f}"+(f" ± {r['dp']:.2f}" if r["dp"] is not None else " (n=1)")
    rows=["| Cenário | "+" | ".join(main_metrics)+" |","|---|"+"---:|"*len(main_metrics)]
    rows.extend("| "+label+" | "+" | ".join(cell(label,m) for m in main_metrics)+" |" for label in series)
    # Diferenças relativas de médias com o mesmo conjunto de sementes em cada política.
    contrasts=[]
    grouped=defaultdict(list)
    for row in individual: grouped[row["politica"]].append(row)
    for policy,rs in grouped.items():
        values=sorted({r["valor"] for r in rs})
        if len(values)<2: continue
        a={r["semente"]:r for r in rs if r["valor"]==values[0]}; b={r["semente"]:r for r in rs if r["valor"]==values[-1]}
        for key in ("desperdicio","mrt","drop"):
            seeds=[s for s in a.keys()&b.keys() if a[s][key] is not None and b[s][key] is not None]
            ref=mean(a[s][key] for s in seeds) if seeds else 0
            if ref:
                contrasts.append(f"- {POLICY_LABEL[policy]}, {values[0]} → {values[-1]}, {key}: "
                                 f"{100*(mean(b[s][key] for s in seeds)/ref-1):+.2f}% ({len(seeds)} sementes emparelhadas).")
    if study in {"EC01", COMPARATIVE}:
        pairs=[]
        for value in sorted({r["valor"] for r in individual}):
            a={r["semente"]:r for r in individual if r["valor"]==value and r["politica"]=="Discard"}
            b={r["semente"]:r for r in individual if r["valor"]==value and r["politica"]=="Recover"}
            for seed in sorted(a.keys()&b.keys()):
                for metric in ("acuracia","desperdicio","tempo_s","mrt","recuperadas"):
                    old,new=a[seed][metric],b[seed][metric]
                    if old is None or new is None: continue
                    pairs.append(dict(lentos_pct=value,semente=seed,metrica=metric,descarte=old,
                                      recuperacao=new,diferenca=new-old,percentual=100*(new-old)/old if old else None))
        if pairs: write_csv(folder/"Dados/Contrastes_Por_Politica.csv",pairs)
    figures="\n\n".join(f"![{label}](Selecionados/{stem}.png)" for stem,label in selected)
    cfg=plan["casos"][0]["cfg"]
    reused=[case["id"] for case in plan["casos"] if plan["resultados"].get(case["id"],{}).get("reaproveitada")]
    origins="\n".join(f"- {case_id} — {plan['resultados'][case_id]['origem']}" for case_id in reused)
    seed_count=len({row["semente"] for row in individual})
    body=f"""# {study} — {STUDIES[study][0]}

O estudo varia {x_param} e mantém os demais parâmetros do protocolo. Valores: {sorted({r['valor'] for r in individual})}.
Execuções válidas: **{len(individual)}/{len(plan['casos'])}**. Sementes: {sorted({r['semente'] for r in individual})}.
Configuração comum: {cfg['NUM_CLIENTS']} clientes, {cfg['NUM_ROUNDS']} agregações, quorum {cfg['AGGREGATION_SIZE']},
taxa {cfg['LEARNING_RATE']}, momentum normal {cfg['MOMENTUM']}, recuperação {cfg['RECOVERY_MOMENTUM']},
distribuição {cfg['DATA_DISTRIBUTION']} e avaliação a cada {cfg['EVALUATION_INTERVAL']} agregações.

## Métricas finais

{chr(10).join(rows)}

## Contrastes descritivos

{chr(10).join(contrasts) or 'Sem contraste percentual definido.'}

## Figuras selecionadas

{figures or 'Nenhum gráfico prioritário habilitado com dados definidos.'}

## Métodos e limites

As bandas representam ± um desvio padrão amostral. Com uma observação, o desvio fica indefinido.
Em tempo e trabalho, a curva mantém o último valor observado dentro da interseção dos suportes de todas as séries
disponíveis. Em agregações, usam-se as versões observadas em comum. Os gráficos por parâmetro mostram os níveis
avaliados. N/A indica métrica indefinida, incluindo utilização da fila com zero vagas e cenários de descarte.
Passos pendentes e custos de drenagem aparecem separadamente nos CSVs. Os eventos brutos são referenciados pelo índice.

Painéis de escala idêntica por sobreposição: {', '.join(sorted(set(overlapping))) or 'nenhum'}.
Gráficos sem suporte comum ou métrica definida: {', '.join(sorted(set(unavailable))) or 'nenhum'}.
Resultados descritivos de simulação, sujeitos à ordem de chegada e à disponibilidade dos atores.
"""
    model = plan.get("ambiente", {}).get("cnn")
    if model:
        body += (f"\nDataset: {cfg.get('DATASET', 'CIFAR10')}. CNN com entrada {model['entrada']}, "
                 f"{model['classes']} classes, {model['parametros']} parâmetros e "
                 f"{model['bytes_float32']} bytes de parâmetros float32.\n")
    if study == COMPARATIVE:
        body += "\n" + compare_a06b(folder, plan) + "\n"
    body += (f"\n## Proveniência\n\n"
             f"Resultados reaproveitados: {len(reused)}/{len(individual)}.\n\n"
             f"{origins}\n\n"
             "[Resultados individuais e cenários](Dados/Resultados_por_Semente.csv).\n")
    if seed_count == 1:
        body += "\nResultados preliminares de uma única semente.\n"
    (folder/"Relatorio.md").write_text(body,encoding="utf8")
