# A05 — Comparação entre descarte e recuperação

Válidas: 6/6. Falhas: nenhuma. Pendentes: nenhuma. Quorum 4, sementes emparelhadas 202, 303 e 404, 100 agregações, mesma heterogeneidade e recursos da A04. SGD fixo e FedAvg convencional. As curvas temporais mostram média ± DP amostral no suporte comum às sementes representadas e não são prolongadas. Número de sementes por ponto. Ocupação da fila em Descarte é N/A.

## Individual

| Teste | Semente | Acurácia (%) | Loss | Passos | Desperdício (passos) | Desperdício (%) | Recuperação (passos) | Comunicação (MB) | Janela (s) | MRT (s) | Obsoletas (%) | Recuperadas agregadas |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D202 | 202 | 35.20 | 1.90 | 59887.00 | 38920.00 | 64.99 | 0.00 | 482.65 | 430.50 | 0.33 | 58.51 | 0.00 |
| R202 | 202 | 36.23 | 1.84 | 58465.00 | 32148.00 | 54.99 | 2860.00 | 542.18 | 468.16 | 2.26 | 61.23 | 65.00 |
| D303 | 303 | 33.17 | 1.94 | 58691.00 | 34392.00 | 58.60 | 0.00 | 472.98 | 395.11 | 0.52 | 57.42 | 0.00 |
| R303 | 303 | 38.20 | 1.79 | 54824.00 | 30634.00 | 55.88 | 2880.00 | 537.72 | 391.39 | 2.12 | 58.23 | 42.00 |
| D404 | 404 | 30.46 | 1.85 | 55857.00 | 36440.00 | 65.24 | 0.00 | 462.32 | 419.38 | 0.26 | 56.55 | 0.00 |
| R404 | 404 | 32.51 | 1.81 | 56531.00 | 32600.00 | 57.67 | 2700.00 | 521.10 | 456.92 | 2.36 | 55.62 | 29.00 |

## Média e variabilidade

| Métrica | Descarte | Recuperação |
|---|---|---|
| Acurácia (%) | 32.94 ± 2.38 | 35.65 ± 2.89 |
| Loss | 1.90 ± 0.04 | 1.81 ± 0.02 |
| Passos | 58145.00 ± 2069.74 | 56606.67 ± 1821.68 |
| Desperdício (passos) | 36584.00 ± 2267.43 | 31794.00 ± 1029.70 |
| Desperdício (%) | 62.94 ± 3.76 | 56.18 ± 1.37 |
| Recuperação (passos) | 0.00 ± 0.00 | 2813.33 ± 98.66 |
| Comunicação (MB) | 472.65 ± 10.17 | 533.66 ± 11.11 |
| Janela (s) | 414.99 ± 18.10 | 438.82 ± 41.46 |
| MRT (s) | 0.37 ± 0.14 | 2.25 ± 0.12 |
| Obsoletas (%) | 57.49 ± 0.98 | 58.36 ± 2.80 |
| Recuperadas agregadas | 0.00 ± 0.00 | 45.33 ± 18.23 |

## Diferenças emparelhadas (Recuperação menos Descarte)

| Semente | Acurácia (%) | Loss | Passos | Desperdício (passos) | Desperdício (%) | Recuperação (passos) | Comunicação (MB) | Janela (s) | MRT (s) | Obsoletas (%) | Recuperadas agregadas |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 202 | +1.03 | -0.06 | -1422.00 | -6772.00 | -10.00 | +2860.00 | +59.53 | +37.66 | +1.93 | +2.72 | +65.00 |
| 303 | +5.03 | -0.15 | -3867.00 | -3758.00 | -2.72 | +2880.00 | +64.73 | -3.72 | +1.60 | +0.81 | +42.00 |
| 404 | +2.05 | -0.04 | +674.00 | -3840.00 | -7.57 | +2700.00 | +58.78 | +37.55 | +2.10 | -0.93 | +29.00 |

A diferença de acurácia é em pontos percentuais. Variações percentuais e valores absolutos estão em [Contrastes](Dados/Contrastes.csv). A [meta de 40%](Dados/Meta_40.csv) registra primeira chegada e a primeira versão acima da meta até o fim, com custo em passos, MB e segundos. Sem cruzamento, os custos ficam indefinidos.

![Acuracia Tempo](Selecionados/Acuracia_Tempo.png)

Mostra a rapidez da aprendizagem no relógio do servidor.

![Acuracia Trabalho](Selecionados/Acuracia_Trabalho.png)

Compara a aprendizagem em função de passos observados em suporte comum.

![Desperdicio](Selecionados/Desperdicio.png)

Mostra a parcela do trabalho definitivamente descartada.

![Comunicacao](Selecionados/Comunicacao.png)

Mostra o custo de tensores.

## Parecer

- desperdício: 3 reduções e 0 aumentos em 3 pares. Diferença média -4790.00.
- acurácia: 0 reduções e 3 aumentos em 3 pares. Diferença média +2.70.
- trabalho total: 2 reduções e 1 aumentos em 3 pares. Diferença média -1538.33.
- comunicação: 0 reduções e 3 aumentos em 3 pares. Diferença média +61.01.
- MRT: 0 reduções e 3 aumentos em 3 pares. Diferença média +1.88.

A recuperação competitiva exige examinar diferenças nos sentidos desfavoráveis e o orçamento comum das curvas. Três sementes são uma avaliação inicial de variabilidade; não se conclui equivalência ou significância. A A04 aprovou quorum 4 por comparação operacional em uma semente. A A05 usa esse quorum fixo, portanto não replica o efeito causal de mudar o quorum sobre estabilidade. Use os contrastes de obsolescência e tempos para interpretar os benefícios da recuperação.

O desfecho por origem e por tentativa é auditável. A aceitação permite que o item espere no buffer; sem um grupo compatível até o corte, permanece pendente. O critério Recent também pode revogar a aceitação antes da agregação.

| Teste | Origens encaminhadas | Tentativas | Aceitas | Revogadas | Agregadas | Aceitas no buffer | Origens descartadas | Origens pendentes | Passos recuperação descartada | Passos recuperação pendente |
|---|---|---|---|---|---|---|---|---|---|---|
| R202 | 97 | 145 | 66 | 1 | 65 | 0 | 28 | 4 | 1100 | 20 |
| R303 | 88 | 146 | 48 | 6 | 42 | 0 | 42 | 4 | 1620 | 20 |
| R404 | 79 | 137 | 36 | 7 | 29 | 0 | 46 | 4 | 1800 | 40 |
 Tarefas pendentes têm seu desfecho censurado. Os custos da drenagem e os custos desconhecidos são separados. Estudos definitivos ficam fora desta entrega.


### S?ntese das hip?teses

- **H1, sustentada nas tr?s sementes.** Desperd?cio caiu 17,40%, 10,93% e 10,54% nos pares 202, 303 e 404. O resultado vale para o cen?rio e a implementa??o avaliados.
- **H2, sustentada descritivamente no or?amento de 400 contribui??es.** A acur?cia final subiu 1,03, 5,03 e 2,05 pontos percentuais e a perda caiu nos tr?s pares. Nenhuma das seis execu??es cruzou 40%. A aproxima??o das curvas n?o demonstra equival?ncia.
- **H3, sustentada para comunica??o e espera.** A comunica??o subiu entre 12,33% e 13,69%, e o MRT entre 1,60 e 2,10 s. O tempo total n?o teve tend?ncia ?nica: cresceu em duas sementes e caiu em uma. Mais obsolesc?ncia apareceu em duas de tr?s sementes, embora o quorum 4 tenha reduzido a obsolesc?ncia na A04 em ambas as pol?ticas.
- **H4, sustentada.** Houve 150 aceita??es de tentativa, 136 contribui??es recuperadas agregadas e 14 revoga??es. Nenhuma aceita??o restante ficou no buffer no corte. Foram medidos 4.520 passos de recupera??o em origens descartadas e 80 passos de recupera??o em origens ainda pendentes. A situa??o destas ?ltimas n?o equivale a desperd?cio definitivo.

N?o houve evid?ncia de que recuperar diminu?sse sistematicamente a dura??o da janela. A estrutura e o encerramento est?o validados para iniciar os estudos de caso em outra etapa. O resultado de tr?s sementes, um particionamento Non-IID e um cen?rio de refer?ncia sustenta a escolha do protocolo, sem generalizar os efeitos a todos os n?veis dos estudos.
