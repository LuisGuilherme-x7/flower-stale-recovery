# A06 — Diagnóstico da aprendizagem

## Objetivo e protocolo

C01 executou o FedAvg síncrono oficial do Flower e exigiu 20 respostas válidas antes de cada uma das 20 agregações. C02 e C03 vieram dos resultados originais D202 e R202 da A05, com 100 versões e quorum 4. Os três cenários consumiram 400 contribuições. Usaram a semente 202, mesma CNN, CIFAR-10 Non-IID com Dirichlet 0,5, divisão local 80/20, SGD 0,01 sem momentum, uma época completa para treino normal, lote 32 e quatro CPUs Ray. Os mesmos oito clientes receberam fator de lentidão 4. C01 não faz recuperação, descarte por obsolescência nem adaptação. C02 e C03 foram reutilizados.

A janela termina ao concluir a última avaliação global. O Flower oficial coleta respostas em seu próprio ciclo, com polling diferente do servidor semissíncrono. Espera por ator, transporte, carregamento e polling não são identificáveis isoladamente. Portanto, o resíduo entre despacho e coleta após deduzir treino e atraso artificial não equivale a espera pura por recursos.

## Revisão antes do treino

A CNN e a normalização coincidem com o Quickstart do Flower. A inicialização usa os mesmos parâmetros padrão PyTorch e a mesma chamada de semente antes de construir a CNN. O hash de código A05 foi verificado e a avaliação da versão zero também é comparável. O treino usa `model.train()`, entropia cruzada, `zero_grad`, retropropagação e SGD. O Quickstart apresentado usa momentum 0,9; a A05 intencionalmente usa zero e corte de gradiente 20 para treino normal. O corte e os parâmetros foram preservados na A06. A avaliação usa `model.eval()`, sem gradientes, acertos por argmax e soma da perda dividida pelo número de imagens. Essa ponderação trata corretamente o lote final menor. O FedAvg pondera pelo número de exemplos locais, e os tamanhos de partição reportados coincidem cliente a cliente com D202 e R202.

Os tamanhos de treino vão de 667 a 3853 exemplos. O total de passos por treino normal é o teto do número de exemplos dividido por 32, com uma época. A avaliação usa o split de teste público e a validação 80/20 é preservada sem calibrar os hiperparâmetros pelo teste. Não foi identificado erro de aprendizagem que invalide a A05. [Quickstart PyTorch oficial](https://flower.ai/docs/framework/tutorial-series-get-started-with-flower-pytorch.html)

## Resultados no orçamento de 400 contribuições

| Cenário | Versões | Acurácia (%) | Loss | Passos | Exemplos | Janela (s) | MB | Passos desperdiçados | Origens | Top 3 (%) | Tempo médio por agregação (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C01 | 20 | 30.83 | 1.9026 | 25220 | 799820 | 227.14 | 198.42 | 0 | 20 | 15.00 | 11.36 |
| C02 | 100 | 35.20 | 1.8970 | 59887 | 1899060 | 430.50 | 482.65 | 38920 | 12 | 37.50 | 4.30 |
| C03 | 100 | 36.23 | 1.8367 | 58465 | 1854180 | 468.16 | 542.18 | 32148 | 18 | 36.75 | 4.68 |

| Cenário | DP temporal 320–400 (p.p.) | Queda máxima (p.p.) | Salto máximo de loss | Vazão agregada (atualizações/s) | Avaliação total (s) | Treino médio (s) | Atraso artificial médio (s) | Despacho–coleta médio (s) |
|---|---|---|---|---|---|---|---|---|
| C01 | 0.901 | 1.800 | 0.055 | 1.761 | 39.389 | 0.713 | 0.943 | 6.529 |
| C02 | 2.828 | 6.790 | 0.269 | 0.929 | 244.427 | 0.797 | 0.953 | 7.453 |
| C03 | 2.954 | 7.370 | 0.304 | 0.854 | 273.405 | 0.884 | 1.181 | 8.226 |

O desvio padrão é temporal no trecho 320–400 contribuições. As cadências de avaliações diferem, então variações por ponto não são diretamente comparáveis como se fossem amostradas com o mesmo intervalo. A perda menor, maior acurácia ou menor oscilação são diferenças em magnitude, sem teste estatístico a partir de uma semente. Em C01, fila, ajudantes e recuperação são N/A; desperdício zero foi observado porque as 400 tarefas válidas foram agregadas. Custos pós-corte da A05 ficam fora das séries.

### Meta de 40%

| Cenário | Atingiu 40% | Versão | Passos | Segundos |
|---|---|---|---|---|
| C01 | Não | N/A | N/A | N/A |
| C02 | Não | N/A | N/A | N/A |
| C03 | Não | N/A | N/A | N/A |

### Comparação sem extrapolação

| Eixo | Teto comum | Cenário | Ponto efetivo | Acurácia (%) | Loss |
|---|---|---|---|---|---|
| trabalho | 25220.00 | C01 | 25220 | 30.83 | 1.9026 |
| trabalho | 25220.00 | C02 | 24778 | 23.16 | 2.2959 |
| trabalho | 25220.00 | C03 | 25189 | 22.69 | 2.1142 |
| tempo_s | 227.14 | C01 | 227.14000000001397 | 30.83 | 1.9026 |
| tempo_s | 227.14 | C02 | 224.40600000007544 | 24.75 | 2.2188 |
| tempo_s | 227.14 | C03 | 225.5779999999795 | 21.17 | 2.1868 |
| contribuicoes | 400.00 | C01 | 400 | 30.83 | 1.9026 |
| contribuicoes | 400.00 | C02 | 400 | 35.20 | 1.8970 |
| contribuicoes | 400.00 | C03 | 400 | 36.23 | 1.8367 |
| exemplos | 799820.00 | C01 | 799820 | 30.83 | 1.9026 |
| exemplos | 799820.00 | C02 | 785740 | 23.16 | 2.2959 |
| exemplos | 799820.00 | C03 | 798889 | 22.69 | 2.1142 |
| versao | 20.00 | C01 | 20 | 30.83 | 1.9026 |
| versao | 20.00 | C02 | 20 | 17.00 | 2.4827 |
| versao | 20.00 | C03 | 20 | 17.12 | 2.3327 |

Nas figuras G01–G05 só aparecem pontos medidos dentro da interseção do eixo X. Na tabela, usa-se a última avaliação observada antes ou no teto comum. O eixo de versões é apenas descritivo, pois uma versão não consome a mesma quantidade de contribuições entre as arquiteturas. G06 usa a diferença em degraus entre últimos modelos efetivamente avaliados, sem interpolação linear ou extrapolação. O ganho final de C01 sobre o melhor semissíncrono foi -5.40 p.p.; no teto comum de passos, +7.67 p.p.

### Participação e mecanismos plausíveis

C01 registrou 20 origens e 160 contribuições lentas. C02 registrou 12 origens e 116 contribuições lentas, e C03 18 origens e 166 contribuições lentas. A concentração nas três maiores origens foi 15.0%, 37.5% e 36.8%, respectivamente. O contraste mostra a diferença de exposição a clientes e perfis de partição. Isso pode afetar a diversidade dos gradientes, mas a associação não isola seu efeito em relação ao orçamento, quorum ou envelhecimento.

O síncrono ficou atrás ao consumir 400 contribuições e à frente no teto comum de passos. O custo do trabalho que não chega ao FedAvg explica parte dessa diferença de eficiência. O contraste também combina participação, quorum e cadência de avaliações, e a baixa acurácia final não pode ser atribuída só à arquitetura semissíncrona. Na referência síncrona, a loss local média ponderada passou de 2.2463 na primeira rodada para 1.4644 na última. Junto com a loss global, isso mostra progresso sob o protocolo fixo, sem identificar se taxa, momentum ou duração limitam a acurácia. Os tamanhos de partição e o Non-IID também podem impor deriva local. Essas hipóteses requerem controles separados. A rede e o conjunto de teste foram mantidos, então sua contribuição individual não é identificada neste desenho.

A [linha do tempo síncrona](Linhas_do_Tempo/Linha_do_Tempo_Sincrono.png) marca cada versão após a última resposta do grupo de 20. Nas linhas da A05, novas tarefas e respostas atravessam versões porque o servidor pode avançar após quatro contribuições elegíveis. Os caminhos das execuções A05 estão em `config.json` e são relativos ao projeto original.

![Acurácia por passos](Graficos/G01_Acuracia_Trabalho.png)

![Diferença de acurácia](Graficos/G06_Diferenca_Acuracia.png)

## Parecer

**Aprovada com ressalvas.** A A06 verificou o código de aprendizagem e produziu um controle utilizável com a mesma configuração básica. Recomendo manter as configurações da A05 na A07, com avaliação por passos e diversidade de origens, sem estabelecer 40% como resultado garantido.

O síncrono ficou atrás ao consumir 400 contribuições e à frente no teto comum de passos. O custo do trabalho que não chega ao FedAvg explica parte dessa diferença de eficiência. O contraste também combina participação, quorum e cadência de avaliações, e a baixa acurácia final não pode ser atribuída só à arquitetura semissíncrona. Para separar o efeito da regra de sincronização, a comparação adicional mínima seria um controle com o mesmo orçamento de passos e política de seleção das origens entre arquiteturas, registrado com mais de uma semente. Para isolar partições ou SGD seria necessário um contraste adicional que alterasse apenas um desses fatores. Nenhum desses experimentos foi executado.

