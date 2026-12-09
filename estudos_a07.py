"""Orquestra as matrizes A07 e reaproveita somente execuções verificadas."""
from collections import Counter
from datetime import datetime
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
import json
import math
import os
import subprocess
import sys

from filelock import FileLock
from csv import DictReader, Error as CsvError
from run import ROOT, configure_data_cache, execute_study, scenario, scientific
from pytorchexample.dataset_config import DATASETS, model_details

RESULTS = ROOT / "Resultados_A07"
FASHION_RESULTS = ROOT / "Resultados_FashionMNIST"
COMPARATIVE = "Teste_Comparativo"
STUDIES = {
    COMPARATIVE: ("Fashion-MNIST e referência CIFAR-10 da A06B", "SLOW_CLIENT_PERCENTAGES",
                  "SLOW_CLIENT_PERCENTAGE", "Lentos", "Clientes lentos (%)"),
    "EC01": ("Percentual de clientes lentos", "SLOW_CLIENT_PERCENTAGES", "SLOW_CLIENT_PERCENTAGE",
             "Lentos", "Clientes lentos (%)"),
    "EC02": ("Quantidade de ajudantes", "HELPER_VALUES", "NUM_HELPERS", "Ajudantes", "Ajudantes (quantidade)"),
    "EC03": ("Capacidade da fila", "QUEUE_VALUES", "QUEUE_CAPACITY", "Fila", "Capacidade da fila (vagas)"),
}
STUDIES["EC04"] = ("Funcionamento da arquitetura semissíncrona", *STUDIES["EC02"][1:])
POLICY_LABEL = {"Discard": "Descarte", "Recover": "Recuperação"}
COMMON = ("NUM_CLIENTS","NUM_ROUNDS","LOCAL_EPOCHS","BATCH_SIZE","LEARNING_RATE","MOMENTUM",
          "RECOVERY_MOMENTUM","ENABLE_FEDQS","DIRICHLET_ALPHA","AGGREGATION_SIZE","EVALUATION_INTERVAL",
          "SLOW_FACTOR","RECOVERY_STEPS","MAX_RECOVERY_ATTEMPTS")
EDITABLE = ("GRADIENT_CLIP", "MAX_STALENESS", "RECOVERY_LR", "PROXIMAL_MU",
            "RECENT_WINDOW", "MAX_BATCHES")
# A execução comparativa de 08/12/2026 incluía plots.py no hash.
# O hash antigo é aceito somente para a mesma revisão do código científico.
LEGACY_CODE = {
    "1ae3aa9132b39cb77db5c815afc1440b29ebc70bed825f0b6aff470a7372550d":
        "17c0cc763c451dc76d5234730998784cbe810e70cc833fb6513d8f74fca3f3e2",
}


def matrix(study, options):
    if study == "EC04":
        reference = options["REFERENCE_HELPERS"]
        cases = [dict(case, id=case["id"].replace("EC02_", "EC04_", 1), referencia=case["value"]==reference)
                 for case in matrix("EC02", options)]
        if not any(case["referencia"] for case in cases):
            raise ValueError("REFERENCE_HELPERS precisa constar em HELPER_VALUES.")
        if len(options["HELPER_VALUES"]) > 4:
            raise ValueError("O EC04 aceita até quatro quantidades de ajudantes por figura.")
        if options["COMPARE_WITH_DISCARD"]:
            for case in tuple(cases):
                if case["referencia"]:
                    cfg = dict(case["cfg"], label="Descarte", ENABLE_RECOVERY=False, HELPER_PARTITIONS=[])
                    cases.append(dict(case, id=case["id"]+"_Discard", cfg=cfg, policy="Discard"))
        return cases
    title, values_key, variable, prefix, _ = STUDIES[study]
    paired = study in {"EC01", COMPARATIVE}
    values, seeds, policies = (list(options[k]) for k in (values_key, "SEEDS", "POLICIES"))
    if any(not seq or len(seq) != len(set(seq)) for seq in (values, seeds, policies)):
        raise ValueError("Valores, sementes e políticas precisam ser não vazios e distintos.")
    if not set(policies) <= POLICY_LABEL.keys():
        raise ValueError("Políticas válidas: Discard e Recover.")
    if not paired and policies != ["Recover"]:
        raise ValueError("EC02 e EC03 variam parâmetros exclusivos da recuperação.")
    fixed = scientific(**{k: options[k] for k in COMMON},
        DATA_DISTRIBUTION=options["DATA_DISTRIBUTION"].replace("NON_IID","Non-IID"),
        RAY_CPUS=options["RAY_CPUS"] if "RAY_CPUS" in options else options["NUM_CPUS"],
        DATASET=options["DATASET"])
    fixed.update({key: options[key] for key in EDITABLE if key in options})
    fixed.update({k: options[k] for k in ("NUM_HELPERS","QUEUE_CAPACITY","SLOW_CLIENT_PERCENTAGE") if k in options})
    cases = []
    for seed in seeds:
        assign = dict(fixed,SEED=seed)
        helpers = None
        if paired and "Recover" in policies:
            helpers = scenario(**dict(assign,SLOW_CLIENT_PERCENTAGE=max(values)))["HELPER_PARTITIONS"]
        for value in values:
            for policy in policies:
                recover = policy == "Recover"
                cfg = dict(assign, **{variable: value}, ENABLE_RECOVERY=recover)
                if helpers is not None and recover:
                    cfg["HELPER_PARTITIONS"] = helpers
                if paired:
                    label=f"{value:g}% de clientes lentos — {POLICY_LABEL[policy]}"
                elif study=="EC02":
                    label="1 ajudante" if value==1 else f"{value} ajudantes"
                else:
                    label="1 vaga na fila" if value==1 else f"{value} vagas na fila"
                value_label=str(value).replace(".","p")+("pct" if paired else "")
                case=f"{study}_{prefix}_{value_label}_{policy}_Seed{seed}" if paired else f"{study}_{prefix}_{value_label}_Seed{seed}"
                resolved = scenario(label,**cfg)
                if paired and float(value)!=resolved["EFFECTIVE_SLOW_PERCENTAGE"]:
                    resolved["label"]+=f" ({resolved['EFFECTIVE_SLOW_PERCENTAGE']:g}% efetivos)"
                cases.append(dict(id=case,value=value,policy=policy,cfg=resolved))
    return cases


def code_digest():
    paths=sorted([ROOT/"run.py",ROOT/"pyproject.toml",*(ROOT/"pytorchexample").glob("*.py")])
    return sha256(b"".join(p.read_bytes() for p in paths if p.name != "plots.py")).hexdigest()


def filesystem_path(path):
    """Usa a sintaxe de caminho longo do Windows sem mudar o caminho registrado."""
    if os.name != "nt":
        return path
    absolute = os.path.abspath(path)
    prefix = "\\\\?\\"
    if len(absolute) < 248 or absolute.startswith(prefix):
        return path
    if absolute.startswith("\\\\"):
        return Path(prefix + "UNC\\" + absolute[2:])
    return Path(prefix + absolute)


def get_json(path, default=None):
    path = filesystem_path(path)
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else default


def save(path, payload):
    path.parent.mkdir(parents=True,exist_ok=True)
    staging=path.with_suffix(".tmp")
    staging.write_text(json.dumps(payload,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf8")
    staging.replace(path)


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()


def dataset_revision(dataset="CIFAR10"):
    cache=Path(os.environ.get("HF_DATASETS_CACHE", ROOT/".cache/datasets"))
    source=DATASETS[dataset][0].replace("/", "___")
    versions=list(cache.glob(f"{source}*/*/*/*/dataset_info.json"))
    return versions[0].parent.name if len(versions)==1 else None


def environment(dataset="CIFAR10"):
    return dict(dataset=dataset, cnn=model_details(dataset), revisao_dataset=dataset_revision(dataset),
                python=".".join(map(str,sys.version_info[:3])),
                dependencias={name:version(name) for name in ("flwr","ray","torch","torchvision","datasets","flwr-datasets","numpy")})


def settings(cfg):
    return dict({"DATASET": "CIFAR10"}, **{k:v for k,v in cfg.items() if k!="label"})


def key_for(cfg, core, env):
    return digest([settings(cfg),core,env])


def read(path):
    with filesystem_path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = list(DictReader(stream, strict=True))
    if any(None in row or None in row.values() for row in rows):
        raise ValueError(f"CSV truncado ou com colunas divergentes: {path.name}")
    return rows


def csvs_ok(path,cfg):
    """Confere configuração, versões, telemetria, conservação e encerramento."""
    recorded=get_json(path/"config.json")
    if not recorded or settings(recorded[0])!=settings(cfg):
        raise ValueError("Configuração efetiva não coincide.")
    data=path/"Dados"
    rows,events,clients,queue,summary=(read(data/(name+".csv")) for name in
        ("metricas_globais","eventos_atualizacoes","metricas_clientes","eventos_fila","resumo_cenarios"))
    total,group,interval=(cfg[k] for k in ("NUM_ROUNDS","AGGREGATION_SIZE","EVALUATION_INTERVAL"))
    end=float(summary[0]["tempo_s"])
    if [int(r["agregacao"]) for r in rows]!=list(range(total+1)):
        raise ValueError("Versões incompletas.")
    expected={0,total,*range(interval,total,interval)}
    if {int(r["agregacao"]) for r in rows if r["acuracia"]!=""}!=expected or any(
        not all(math.isfinite(float(r[k])) for k in ("acuracia","loss")) for r in rows if r["acuracia"]!=""):
        raise ValueError("Cadência ou valores de avaliação inválidos.")
    by={}
    for r in events:
        event=r["evento"]
        if event in {"falha_tecnica","pendente_sem_medicao"}:
            raise ValueError("Falha técnica ou custo desconhecido.")
        if event in {"treino_enviado","recuperacao_enviada","agregada"} and float(r["tempo_s"])>end:
            raise ValueError("Evento científico após o corte.")
        by.setdefault(event,[]).append(r)
    ids=lambda tag:{r["id"] for r in by.get(tag,[])}
    ag=by.get("agregada",[])
    resolved=[ids("agregada"),ids("descarte"),ids("pendente") & ids("chegada")]
    if (len(ag)!=total*group or len(ids("agregada"))!=len(ag)
        or len({(r["versao_resultante"],r["origem"]) for r in ag})!=len(ag)
        or Counter(int(r["versao_resultante"]) for r in ag)!=Counter({i:group for i in range(1,total+1)})
        or set.union(*resolved)!=ids("chegada") or sum(map(len,resolved))!=len(ids("chegada"))):
        raise ValueError("Conservação de atualizações ou quorum inválido.")
    for row in [*rows,summary[0]]:
        if sum(int(row[k]) for k in ("passos_normais","passos_recuperacao"))!=sum(
                int(row["passos_"+tag]) for tag in ("agregados","desperdicados","pendentes","falhas")):
            raise ValueError("Custos não conservados.")
    if sum(int(r["steps"]) for r in clients if r["apos_encerramento"]=="False")!=sum(
            int(summary[0][k]) for k in ("passos_normais","passos_recuperacao")):
        raise ValueError("Telemetria de custos divergente.")
    if sum(int(r["steps"]) for r in clients if r["apos_encerramento"]=="True") != int(summary[0]["passos_pos_corte"]):
        raise ValueError("Custo de drenagem divergente.")
    if not cfg["ENABLE_FEDQS"] and any(
        float(r["lr"]) != cfg["RECOVERY_LR" if r["modo"]=="train.recovery" else "LEARNING_RATE"]
        or float(r["momentum"]) != cfg["RECOVERY_MOMENTUM" if r["modo"]=="train.recovery" else "MOMENTUM"]
        for r in clients):
        raise ValueError("Configura??o do otimizador diverge da telemetria.")
    return rows,events,clients,queue,summary[0]


def reference_entries(core,env):
    folder=ROOT/"Auditorias/A06B_Ajuste_Final"
    plan=get_json(folder/"config.json",{})
    if env["dataset"] != "CIFAR10" or plan.get("codigo_sha256")!=core or not env["revisao_dataset"]:
        return {}
    registry=get_json(folder/"execucoes.json",{})
    refs={}
    for test,cfg in plan["tests"].items():
        if cfg["MOMENTUM"]!=.9 or cfg["EVALUATION_INTERVAL"]!=10 or "path" not in registry.get(test,{}):
            continue
        log=folder/f"{test}.log"
        # A06B foi executada offline e registrou a revisão usada no carregamento.
        if not log.is_file() or env["revisao_dataset"] not in log.read_text(encoding="utf-8-sig",errors="replace"):
            continue
        refs[key_for(cfg,core,env)]={"path":registry[test]["path"],"origem":f"A06B {test}"}
    return refs


def valid_entry(record,cfg):
    if not record:
        return False
    try:
        path=(ROOT/record["path"]).resolve()
        return path.is_relative_to(ROOT) and bool(csvs_ok(path,cfg))
    except (OSError,ValueError,KeyError,IndexError,TypeError,CsvError):
        return False


def worker(config_file):
    from pytorchexample.metrics import Observations
    from pytorchexample import plots, server_app
    payload=get_json(Path(config_file))
    cfg=payload["cfg"]
    if payload["codigo"]!=code_digest() or payload["ambiente"]!=environment(cfg["DATASET"]):
        raise RuntimeError("O código científico ou o ambiente mudou após a preparação.")
    # Adiciona apenas telemetria ao console, sem alterar a estratégia ou os CSVs.
    class Progress(Observations):
        last_evaluation=None

        def global_row(self, version, accuracy, loss, buffer_size, active, **measurements):
            super().global_row(version,accuracy,loss,buffer_size,active,**measurements)
            if accuracy is not None:
                self.last_evaluation=(version,accuracy,loss)
            v,acc,err=self.last_evaluation
            effective=sum(r["evento"]=="agregada" and r.get("recuperada") for r in self.events)
            occupied=self.queue[-1]["ocupacao"] if self.queue else 0
            print(f"A07_PROG|Agregação {version}/{cfg['NUM_ROUNDS']} | "
                  f"v{v}: acurácia {acc:.2f}% e loss {err:.4f} | fila {occupied} | "
                  f"recuperadas agregadas {effective} | {self.time():.1f} s",flush=True)
    server_app.Observations=Progress
    # A publica??o l? os eventos e gera a linha do tempo uma ?nica vez.
    plots.timeline=lambda *_:None
    if payload["ambiente"]["revisao_dataset"]:
        os.environ.setdefault("HF_DATASETS_OFFLINE","1")
        os.environ.setdefault("HF_HUB_OFFLINE","1")
    result=execute_study(payload["staging"],[cfg],metric_charts=False)
    print(f"A07_RESULT|{result}",flush=True)


def train_one(folder,case,signature,core,env):
    jobs=folder/"Dados/Preparacao"
    jobs.mkdir(parents=True,exist_ok=True)
    job=jobs/(case["id"]+".json")
    staging=f"A07_{signature[:20]}_{folder.name}"
    save(job,{"cfg":case["cfg"],"codigo":core,"ambiente":env,"staging":staging})
    target=RESULTS/case["cfg"]["DATASET"]/"Execucoes_Compartilhadas"/signature/folder.name
    record={"path":target.relative_to(ROOT).as_posix(),"origem":case["id"]}
    if target.exists():
        if valid_entry(record,case["cfg"]):
            return record
        target=target.with_name(target.name+"_"+datetime.now().strftime("%H%M%S_%f"))
        record["path"]=target.relative_to(ROOT).as_posix()
    target.parent.mkdir(parents=True,exist_ok=True)
    candidates=sorted((ROOT/"Resultados"/staging).glob("Execucao_*"),reverse=True)
    for candidate in candidates:
        if valid_entry({"path":candidate.relative_to(ROOT).as_posix()},case["cfg"]):
            target.parent.mkdir(parents=True,exist_ok=True)
            candidate.replace(target)
            return record
    log=jobs/(case["id"]+".log")
    output=None
    with log.open("a",encoding="utf8") as logfile:
        with subprocess.Popen([sys.executable,"-X","utf8",__file__,"--worker",str(job)],cwd=ROOT,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf8",errors="replace") as proc:
            try:
                for line in proc.stdout:
                    logfile.write(line)
                    if line.startswith("A07_PROG|"): print(line.split("|",1)[1].rstrip(),flush=True)
                    if line.startswith("A07_RESULT|"): output=Path(line.split("|",1)[1].strip())
            except KeyboardInterrupt:
                proc.terminate()
                raise
            status=proc.wait()
    if status or output is None:
        raise RuntimeError(f"{case['id']} incompleta. Consulte {log}.")
    csvs_ok(output,case["cfg"])
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        raise RuntimeError(f"Destino já existe: {target}")
    if not output.resolve().is_relative_to((ROOT/"Resultados"/staging).resolve()):
        raise RuntimeError("Saída fora da área de preparação.")
    output.replace(target)
    return record


def run_study(study,options):
    from graficos_a07 import export_study

    flags={k:v for k,v in options.items() if k.startswith("PLOT_")}
    flags["PLOT_TIMELINE"] = flags["PLOT_TIMELINE"] and options.get("GENERATE_TIMELINE", True)
    if options["ONLY_PLOT"]:
        if options["RESULTS_TO_PLOT"] is None:
            raise ValueError("Defina RESULTS_TO_PLOT com a pasta Execucao_... para gerar gráficos.")
        source=(ROOT/options["RESULTS_TO_PLOT"]).resolve()
        plan=get_json(source/"config.json",{})
        if plan.get("estudo")!=study:
            raise ValueError("A pasta deve conter uma execução deste estudo A07.")
        if any(case["cfg"].get("DATASET", "CIFAR10") != options["DATASET"] for case in plan["casos"]):
            raise ValueError("DATASET deve coincidir com o dataset registrado na execução.")
        target=source/("Replot_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
        export_study(target,plan,flags)
        print(f"Gráficos salvos em {target}",flush=True)
        return
    if study not in {COMPARATIVE,"EC04"}:
        flags["PLOT_TIMELINE"] = True
    cases=matrix(study,options)
    dataset=options["DATASET"]
    if study == COMPARATIVE and dataset != "FashionMNIST":
        raise ValueError("O teste comparativo usa FashionMNIST com a referência histórica CIFAR10.")
    configure_data_cache()
    if not dataset_revision(dataset):
        from pytorchexample.task import global_test
        global_test(dataset)
    core,env=code_digest(),environment(dataset)
    base=(FASHION_RESULTS if study == COMPARATIVE else RESULTS/dataset)/study
    base.mkdir(parents=True,exist_ok=True)
    planned=digest([core,env,cases])
    legacy=LEGACY_CODE.get(core)
    compatible_plans={planned}
    if legacy:
        compatible_plans.add(digest([legacy,env,cases]))
    with FileLock(str(RESULTS/"execucao.lock"),timeout=0):
        folder=None
        if options["RESUME_INTERRUPTED"]:
            for candidate in sorted(base.glob("Execucao_*"),reverse=True):
                previous=get_json(candidate/"config.json",{})
                if previous.get("matriz") in compatible_plans and previous.get("estado")!="completa":
                    folder=candidate
                    break
        if folder is None:
            folder=base/datetime.now().strftime("Execucao_%Y%m%d_%H%M%S_%f")
            folder.mkdir(exist_ok=False)
        plan=get_json(folder/"config.json",{"estudo":study,"matriz":planned,"codigo":core,"ambiente":env,
                                           "estado":"em andamento","casos":cases,"resultados":{}})
        plan.update(matriz=planned,codigo=core)
        save(folder/"config.json",plan)
        idx_path=RESULTS/dataset/"Indice.json"
        index=get_json(idx_path,{})
        a06b=reference_entries(core,env) if options["REUSE_VALID_RESULTS"] else {}
        print(f"{'='*40}\n{study} — {STUDIES[study][0].upper()}\n{'='*40}\n{folder}")
        scheduled=[]
        for case in cases:
            signature=key_for(case["cfg"],core,env)
            result=plan["resultados"].get(case["id"])
            if not valid_entry(result,case["cfg"]):
                candidates=()
                if options["REUSE_VALID_RESULTS"] and env["revisao_dataset"]:
                    candidates=(index.get(signature),a06b.get(signature))
                    if legacy:
                        candidates+= (index.get(key_for(case["cfg"],legacy,env)),)
                result=next((entry for entry in candidates if valid_entry(entry,case["cfg"])),None)
            scheduled.append((case, signature, result))
        new=sum(result is None for _,_,result in scheduled)
        print(f"Execuções novas necessárias: {new} | Resultados disponíveis: {len(cases)-new}",flush=True)
        for number,(case,signature,result) in enumerate(scheduled,1):
            reused=result is not None
            print(f"Cenário: {case['cfg']['label']} | Semente: {case['cfg']['SEED']} | Execução {number}/{len(cases)}",flush=True)
            if not reused:
                result=train_one(folder,case,signature,core,env)
            record=dict(result,reaproveitada=reused,chave=signature)
            plan["resultados"][case["id"]]=record
            index[signature]=result
            save(idx_path,index)
            save(folder/"Dados/Cenarios"/(case["id"]+".json"),record)
            save(folder/"config.json",plan)
            print(f"Concluídas: {number} | Pendentes: {len(cases)-number} | "
                  f"Reaproveitadas: {sum(r['reaproveitada'] for r in plan['resultados'].values())}",flush=True)
        export_study(folder,plan,flags)
        plan["estado"]="completa"
        save(folder/"config.json",plan)
        print(f"Resultados: {folder}",flush=True)


if __name__ == "__main__":
    if len(sys.argv)!=3 or sys.argv[1]!="--worker":
        raise SystemExit("Abra EC01.py, EC02.py ou EC03.py e execute.")
    worker(sys.argv[2])
