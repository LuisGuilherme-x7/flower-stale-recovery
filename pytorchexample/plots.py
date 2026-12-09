"""Gráficos comparáveis entre cenários, com unidades nos eixos."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

ROUNDS = "Agregações globais (quantidade)"
SECONDS = "Tempo (s)"
SPECS = [
    ("accuracy", "Acuracia", ROUNDS, "Acurácia (%)", [("acuracia", "Acurácia")], False),
    ("accuracy", "Acuracia_Tempo", SECONDS, "Acurácia (%)", [("acuracia", "Acurácia")], False),
    ("loss", "Loss", ROUNDS, "Perda (adimensional)", [("loss", "Perda")], False),
    ("computational_work", "Trabalho_Computacional", ROUNDS, "Trabalho computacional (passos)",
     [("passos_normais", "Treinamento normal"), ("passos_recuperacao", "Recuperação"),
      ("passos_desperdicados", "Desperdício confirmado"), ("passos_pendentes", "Pendente")], False),
    ("communication", "Comunicacao", ROUNDS, "Comunicação (MB)",
     [("mb_normal", "Treinamento normal"), ("mb_recuperacao", "Recuperação")], False),
    ("staleness", "Obsolescencia", ROUNDS, "Idade média (versões)",
     [("idade_chegada", "Ao chegar"), ("idade_agregada", "Ao agregar")], False),
    ("throughput", "Vazao", SECONDS, "Vazão (atualizações/s)",
     [("vazao_chegada", "Chegada"), ("vazao_recuperacao", "Recuperação efetiva"),
      ("vazao_descarte", "Descarte")], True),
    ("throughput", "Vazao_Agregacao", SECONDS, "Vazão (agregações/s)", [("vazao_agregacao", "Agregação")], True),
    ("drop", "Drop", SECONDS, "Descarte (%)", [("drop", "Descarte definitivo")], True),
    ("queue_utilization", "Utilizacao_Fila", SECONDS, "Utilização da fila (%)",
     [("utilizacao", "Instantânea"), ("utilizacao_media", "Média ponderada pelo tempo")], True),
    ("mrt", "MRT", SECONDS, "Tempo médio de resposta (s)", [("mrt", "Tempo médio de resposta")], True),
]


def plot(output, curves, enabled):
    output.mkdir(parents=True, exist_ok=True)
    palette = plt.get_cmap("tab10")
    markers = ["o", "s", "^", "D", "v", "P", "X", "*", "<", ">"]
    styles = ["-", "--", ":", "-."]
    for flag, filename, x_label, y_label, series, timed in SPECS:
        if not enabled[flag]:
            continue
        fig, ax = plt.subplots(figsize=(8, 5), layout="constrained")
        x_key = "agregacao" if x_label == ROUNDS else "tempo_s"
        scenario_handles = []
        for index, (label, (points, timeline)) in enumerate(curves.items()):
            source = timeline if timed else points
            color, marker = palette(index % 10), markers[index % len(markers)]
            exists = False
            for style, (key, _) in zip(styles, series):
                items = [(row[x_key], row[key]) for row in source if row[key] is not None]
                if not items:
                    continue
                exists = True
                x, y = zip(*items)
                ax.plot(x, y, color=color, marker=marker, markersize=3, linestyle=style,
                        markevery=max(1, len(x) // 15),
                        drawstyle="steps-post" if key == "utilizacao" else "default")
            scenario_handles.append(Line2D([], [], color=color, marker=marker,
                                           label=label if exists else f"{label} (N/A)"))
        ax.set(xlabel=x_label, ylabel=y_label)
        ax.grid(alpha=0.2)
        if x_key == "agregacao":
            from matplotlib.ticker import MaxNLocator
            ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        graph_legend = ax.legend(handles=scenario_handles, loc="best")
        if len(series) > 1:
            ax.add_artist(graph_legend)
            ax.legend(handles=[Line2D([], [], color="0.25", linestyle=style, label=label)
                               for style, (_, label) in zip(styles, series)],
                      loc="upper center", bbox_to_anchor=(0.5, -0.15), ncols=2)
        fig.savefig(output / f"{filename}.png", dpi=300, facecolor="white")
        plt.close(fig)
def timeline(output, cfg, obs, *, show_discards=False):
    """Intervalos observados dos despachos até a coleta ou o corte."""
    from matplotlib.lines import Line2D

    count = cfg["NUM_CLIENTS"]
    fig, ax = plt.subplots(figsize=(12, max(5, 2 + count * .4)), layout="constrained")
    replies = {row["mensagem"]: row["tempo_s"] for row in obs.clients}
    failures = {row.get("mensagem", row.get("id")): row["tempo_s"] for row in obs.events
                if row["evento"] == "falha_tecnica"}
    roles = ["lento" if i in cfg["SLOW_PARTITIONS"] else
             "ajudante" if i in cfg["HELPER_PARTITIONS"] else "rápido" for i in range(count)]
    colors = {"normal": "#2166ac", "lento": "#b54e16", "recuperação": "#8452a0"}
    versions = set()
    for row in obs.events:
        action, time = row["evento"], row["tempo_s"]
        if show_discards and action == "descarte":
            ax.plot(time, row["origem"]+.2, marker="x", color="#a61b33", ls="none", ms=4)
        if action == "agregada":
            version = row["versao_resultante"]
            if version not in versions:
                ax.axvline(time, color="#75818e", alpha=.45, lw=.7)
                if cfg["NUM_ROUNDS"] <= 20 or version % 10 == 0:
                    ax.text(time, -.6, f"v{version}", ha="center", fontsize=8)
                versions.add(version)
            if row["recuperada"]:
                ax.scatter(time, row["ajudante"]-.2, color="#087b5a", marker="D", zorder=4)
        if action in ("treino_enviado", "recuperacao_enviada"):
            recovery = action == "recuperacao_enviada"
            message = row["mensagem"] if recovery else row["id"]
            client = row["ajudante"] if recovery else row["origem"]
            end = replies.get(message, failures.get(message))
            color = colors["recuperação" if recovery else "lento" if roles[client] == "lento" else "normal"]
            ax.hlines(client, time, min(obs.stop, end) if end is not None else obs.stop,
                      color=color, lw=4, linestyle=":" if end is None or end > obs.stop else "-")
            if message in failures and failures[message] <= obs.stop:
                ax.scatter(failures[message], client, color="#646c78", marker="x", zorder=5)
    ax.axvline(obs.stop, color="#414b55", ls="--")
    ax.set(xlabel="Tempo (s)", ylabel="Clientes", yticks=range(count),
           yticklabels=[f"C{i} · {role}" for i, role in enumerate(roles)],
           ylim=(count-.4, -1), xlim=(0, obs.stop * 1.02),
           title="Despachos observados pelo servidor")
    handles = [Line2D([], [], color=color, lw=4, label=label) for (label, color) in colors.items()]
    handles += [Line2D([], [], ls="none", marker="D", color="#087b5a", label="Recuperação agregada"),
                Line2D([], [], ls="none", marker="x", color="#646c78", label="Falha técnica"),
                Line2D([], [], ls="--", color="#414b55", label="Fim da janela")]
    if show_discards:
        handles.append(Line2D([], [], ls="none", marker="x", color="#a61b33", label="Descarte definitivo"))
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(.5,-.13), ncols=3)
    output.mkdir(parents=True, exist_ok=True)
    fig.savefig(output / "Linha_do_Tempo.png", dpi=300, facecolor="white")
    plt.close(fig)
