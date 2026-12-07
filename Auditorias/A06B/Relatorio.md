# A06B — Ajuste final da aprendizagem

**Validação:** 4/4 execuções válidas. Ocorrências: nenhuma. Os 22 testes unitários passaram antes dos treinamentos. Nenhum resultado da A05 ou A06 foi repetido.

## Objetivo e configuração

Medir a interferência de avaliações globais menos frequentes e comparar momentum fixo no treino normal. A matriz usa a semente 202, os mesmos clientes lentos e ajudantes da A05, 20 clientes, 100 agregações, quorum 4, CNN e CIFAR-10 Non-IID (α = 0,5), SGD 0,01, lote 32, uma época completa, quatro CPUs Ray, duas vagas, dois ajudantes e até duas tentativas de 20 passos. O FedAvg e o Recent foram preservados. Os caminhos de descarte e recuperação usam a mesma regra de obsolescência. Código atual e histórico estão identificados em [config.json](config.json).

Foi mantida a criação de um SGD novo a cada tarefa, sem reaproveitar buffers entre tarefas. O treino normal usa momentum 0 ou 0,9; a recuperação usa momentum fixo 0 em ambos os braços. O servidor avalia apenas em v0, nos múltiplos de dez e na versão final. Os demais checkpoints contêm métricas operacionais, com acurácia e loss vazias. A atualização dos pesos, a revalidação Recent e a formação de grupos ocorrem em todas as versões. 101 registros operacionais e 11 avaliações são esperados em cada execução.

## Resultados

| Teste | Acurácia (%) | Média final (%) | Loss | Passos | Desperdício (passos) | Desperdício (%) | Janela (s) | Avaliações | Avaliação (s) | Avaliação (%) | Atualizações agregadas/s | Agregações/s | Descarte (%) | Fila (%) | MRT (s) | Recuperadas |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A05-D | 35.20 | 32.56 | 1.90 | 59887.00 | 38920.00 | 64.99 | 430.50 | 101.00 | 244.43 | 56.78 | 0.93 | 0.23 | 58.51 | N/A | 0.33 | 0.00 |
| A05-R | 36.23 | 33.05 | 1.84 | 58465.00 | 32148.00 | 54.99 | 468.16 | 101.00 | 273.40 | 58.40 | 0.85 | 0.21 | 53.24 | 84.98 | 2.26 | 65.00 |
| T01 | 29.37 | 26.86 | 1.94 | 58919.00 | 38283.00 | 64.98 | 501.36 | 11.00 | 38.31 | 7.64 | 0.80 | 0.20 | 58.03 | N/A | 0.28 | 0.00 |
| T02 | 31.02 | 29.81 | 2.06 | 56532.00 | 32389.00 | 57.29 | 460.64 | 11.00 | 38.72 | 8.41 | 0.87 | 0.22 | 52.53 | 92.03 | 2.31 | 19.00 |
| T03 | 42.36 | 43.26 | 2.14 | 58491.00 | 36651.00 | 62.66 | 425.22 | 11.00 | 31.78 | 7.47 | 0.94 | 0.24 | 57.81 | N/A | 0.25 | 0.00 |
| T04 | 48.29 | 46.99 | 1.96 | 56890.00 | 31920.00 | 56.11 | 406.17 | 11.00 | 32.06 | 7.89 | 0.98 | 0.25 | 52.80 | 92.32 | 1.96 | 19.00 |

A06B verifica conservação de IDs de origem, quatro origens distintas por versão, 400 contribuições agregadas, partição dos passos em consumidos, desperdiçados, falhas e pendentes, momentum efetivamente observado e custos pós-corte. Custos de drenagem ficam separados e a ocupação no descarte é N/A. Há uma linha do tempo real por teste e CSVs detalhados em `Dados/T01` a `Dados/T04`. Os resultados históricos brutos permanecem no projeto original.

### Frequência de avaliação

- **A05-D → T01.** Avaliação -206.12 s; janela +16.46%; vazão de agregadas -14.13%; obsolescência -0.48 p.p.; descarte -0.48 p.p.; fila N/A p.p.; acurácia -5.83 p.p.
- **A05-R → T02.** Avaliação -234.69 s; janela -1.61%; vazão de agregadas +1.63%; obsolescência -6.00 p.p.; descarte -0.71 p.p.; fila +7.05 p.p.; acurácia -5.21 p.p.

As curvas de aprendizagem antigas foram comparadas apenas em 0, 10, …, 100. A mudança na cadência também pode mudar a ordem dos retornos, obsolescência e participação. O contraste histórico não controla a interação entre avaliação, relógio do servidor e concorrência.

| Teste | Janela menos avaliação (s) | Treinos normais medidos | Treino médio (s) | Despacho–coleta médio (s) |
|---|---|---|---|---|
| A05-D | 186.07 | 964.00 | 0.80 | 7.45 |
| A05-R | 194.75 | 864.00 | 0.88 | 8.23 |
| T01 | 463.05 | 953.00 | 0.95 | 9.93 |
| T02 | 421.92 | 851.00 | 0.92 | 9.17 |
| T03 | 393.44 | 948.00 | 0.81 | 8.45 |
| T04 | 374.11 | 856.00 | 0.80 | 8.07 |

Janela menos avaliação inclui formação dos grupos, despachos, coleta e concorrência. A subtração não estima o tempo que a mesma trajetória teria sob outra cadência, pois o treino pode ocorrer durante uma avaliação. `Dados/A05_Avaliacoes_Comparaveis.csv` preserva os pontos alinhados.

### Momentum no treino normal

- **T01 → T03.** Acurácia final +12.99 p.p.; média das três últimas +16.40 p.p.; loss +0.20; passos -0.73%; maior queda amostrada +1.16 p.p.; recuperadas efetivas +0.00.
- **T02 → T04.** Acurácia final +17.27 p.p.; média das três últimas +17.19 p.p.; loss -0.10; passos +0.63%; maior queda amostrada +1.45 p.p.; recuperadas efetivas +0.00.

A maior queda observada usa os mesmos dez intervalos entre avaliações. A cadência reduzida pode deixar oscilações entre checkpoints invisíveis. A média das três últimas avaliações está na tabela.

### Descarte e recuperação

- **T01 → T02.** Desperdício -15.40%; acurácia +1.65 p.p.; comunicação +6.86%; MRT +2.04 s; janela -40.72 s.
- **T03 → T04.** Desperdício -12.91%; acurácia +5.93 p.p.; comunicação +8.25%; MRT +1.70 s; janela -19.05 s.

Consulte [Contrastes](Dados/Contrastes.csv) para deltas absolutos e percentuais. O denominador zero produz valor indefinido. A menor taxa de descarte não implica por si só menos trabalho desperdiçado.

| Teste | Tentativas | Aceitas | Revogadas | Aceitas no buffer | Agregadas / aceitas (%) |
|---|---|---|---|---|---|
| A05-R | 145.00 | 66.00 | 1.00 | 0.00 | 98.48 |
| T02 | 113.00 | 23.00 | 4.00 | 0.00 | 82.61 |
| T04 | 115.00 | 19.00 | 0.00 | 0.00 | 100.00 |

A efetividade usa aceitações de tentativas como denominador. Uma tentativa revogada e posteriormente repetida não conta como contribuição consumida.

### Aprendizagem por orçamento

| Contraste | Eixo | Teto | Referência (%) | Alternativa (%) | Δ (p.p.) |
|---|---|---|---|---|---|
| A05-D → T01 | tempo_s | 430.50 | 35.2 | 25.74 | -9.46 |
| A05-D → T01 | trabalho | 58919.00 | 32.81 | 29.37 | -3.44 |
| A05-R → T02 | tempo_s | 460.64 | 33.92 | 31.02 | -2.90 |
| A05-R → T02 | trabalho | 56532.00 | 33.92 | 31.02 | -2.90 |
| T01 → T03 | tempo_s | 425.22 | 25.74 | 42.36 | +16.62 |
| T01 → T03 | trabalho | 58491.00 | 25.46 | 42.36 | +16.90 |
| T02 → T04 | tempo_s | 406.17 | 28.51 | 48.29 | +19.78 |
| T02 → T04 | trabalho | 56532.00 | 31.02 | 46.02 | +15.00 |
| T01 → T02 | tempo_s | 460.64 | 25.74 | 31.02 | +5.28 |
| T01 → T02 | trabalho | 56532.00 | 25.46 | 31.02 | +5.56 |
| T03 → T04 | tempo_s | 406.17 | 43.08 | 48.29 | +5.21 |
| T03 → T04 | trabalho | 56890.00 | 43.08 | 48.29 | +5.21 |

A tabela usa o último ponto registrado até o teto comum do par. As curvas mostram avaliações reais e não criam pontos nas versões sem avaliação. Não há extrapolação.

### Meta de 40%

| Teste | Primeira versão com 40% | Tempo (s) | Passos |
|---|---|---|---|
| A05-D | N/A | N/A | N/A |
| A05-R | N/A | N/A | N/A |
| T01 | N/A | N/A | N/A |
| T02 | N/A | N/A | N/A |
| T03 | 40.00 | 171.75 | 22975.00 |
| T04 | 30.00 | 118.78 | 16851.00 |

A tabela registra a primeira avaliação que observou 40%. Cruzamentos entre avaliações podem ocorrer sem registro.

## Quatro figuras para discussão

![G03 Acuracia Trabalho](Graficos/G03_Acuracia_Trabalho.png)

![G05 Desperdicio](Graficos/G05_Desperdicio.png)

![G10 MRT](Graficos/G10_MRT.png)

![G11 Tempo Avaliacao](Graficos/G11_Tempo_Avaliacao.png)

## Parecer

**Aprovada com ressalvas para preparar a A07.** Momentum normal **0,9** para ambas as políticas. A acurácia melhorou na cauda e nos tetos comuns dos dois braços, sem aumento do desperdício absoluto. Observe separadamente a direção da loss e da efetividade da recuperação.

Mantenha taxa 0,01, momentum da recuperação 0,0, quorum 4 e avaliação a cada dez agregações. A configuração recomendada deve ser validada nas demais sementes. O conjunto de teste é descritivo e não há série de validação agregada para avaliar generalização. A escolha é provisória e não implica equivalência, causalidade estrita ou superioridade geral.

- **A05-D → T01.** Avaliação -206.12 s; janela +16.46%; vazão de agregadas -14.13%; obsolescência -0.48 p.p.; descarte -0.48 p.p.; fila N/A p.p.; acurácia -5.83 p.p.
- **A05-R → T02.** Avaliação -234.69 s; janela -1.61%; vazão de agregadas +1.63%; obsolescência -6.00 p.p.; descarte -0.71 p.p.; fila +7.05 p.p.; acurácia -5.21 p.p.

- **T01 → T03.** Acurácia final +12.99 p.p.; média das três últimas +16.40 p.p.; loss +0.20; passos -0.73%; maior queda amostrada +1.16 p.p.; recuperadas efetivas +0.00.
- **T02 → T04.** Acurácia final +17.27 p.p.; média das três últimas +17.19 p.p.; loss -0.10; passos +0.63%; maior queda amostrada +1.45 p.p.; recuperadas efetivas +0.00.

- **T01 → T02.** Desperdício -15.40%; acurácia +1.65 p.p.; comunicação +6.86%; MRT +2.04 s; janela -40.72 s.
- **T03 → T04.** Desperdício -12.91%; acurácia +5.93 p.p.; comunicação +8.25%; MRT +1.70 s; janela -19.05 s.

Os gráficos preservam os pontos observados e mantêm métricas operacionais em todas as versões. Custo adicional de recuperação aparece em trabalho dedicado, comunicação e MRT, conforme os contrastes. Uma execução por condição não permite separar a ordem das respostas do efeito dos parâmetros. A A07 não foi iniciada.

