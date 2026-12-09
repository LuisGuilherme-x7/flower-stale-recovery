# EC01 · Descarte e recuperação

Origem dos resultados: `Execucao_20261208_162753_472763`. Sementes [202]. `FashionMNIST`, 20 clientes, 50 agregações, quorum 4, Non-IID Dirichlet 0.5, SGD com taxa 0.01 e momentum 0.9, avaliação a cada 10 agregações, 2 ajudantes e 2 vagas. Configuração em config.json.

| Lentos (%) | Semente | Política | Acurácia (%) | Desperdício | Passos totais | Descarte (%) | Pendentes recebidas / sem chegada | MRT (s) | Vazão (atualizações/s) |
|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 5 | 202 | Descarte | 82.55 | 22907 | 36352 | 58.51 | 0 / 16 | 0.14 | 1.61 |
| 5 | 202 | Recuperação | 72.98 | 20561 | 34601 | 53.21 | 4 / 14 | 1.09 | 1.60 |
| 25 | 202 | Descarte | 80.28 | 22446 | 34101 | 56.90 | 0 / 16 | 0.25 | 1.16 |
| 25 | 202 | Recuperação | 76.27 | 19783 | 32608 | 51.43 | 4 / 14 | 1.90 | 1.03 |
| 45 | 202 | Descarte | 82.44 | 21846 | 34511 | 56.96 | 1 / 15 | 0.24 | 1.00 |
| 45 | 202 | Recuperação | 82.45 | 18453 | 33324 | 52.00 | 4 / 14 | 1.85 | 1.01 |
| 65 | 202 | Descarte | 81.48 | 22893 | 34996 | 57.72 | 0 / 16 | 0.21 | 0.86 |
| 65 | 202 | Recuperação | 77.13 | 20957 | 34425 | 53.32 | 4 / 14 | 2.06 | 0.89 |

## Leitura das figuras

- G01_Acuracia_Final. G01 compara a acurácia final efetivamente registrada nas duas políticas.
- G02_Ganho_Acuracia. G02 mostra Recuperação menos Descarte em pontos percentuais. Positivo favorece Recuperação.
- G03_Desperdicio. G03 compara passos desperdiçados confirmados. Pendências e drenagem ficam fora.
- G04_Reducao_Desperdicio. G04 mostra a redução percentual pareada até cada agregação. Positivo favorece Recuperação. Com desperdício zero em Descarte, o resultado é N/A.
- G05_Trabalho_Total. G05 soma os passos normais e de recuperação na janela científica.
- G06_Descarte. G06 divide descartes por atualizações originais recebidas. As pendências têm colunas próprias.
- G07_Recuperacoes_Acumuladas. G07 usa somente agregações comprovadas por evento. Aprovação do Recent é uma etapa intermediária.
- G08_Distancia_Cosseno. G08 mantém os pares antes/depois calculados contra a mesma versão global, inclusive rejeições.
- G09_MRT. G09 usa o MRT original, da chegada até a agregação ou o descarte das atualizações resolvidas.
- G10_Vazao. G10 divide o número de contribuições agregadas pelo tempo até o encerramento. A vazão de chegada é outra métrica.

Para o artigo: [G02](Selecionados/G02_Ganho_Acuracia.pdf), [G03](Selecionados/G03_Desperdicio.pdf), [G04](Selecionados/G04_Reducao_Desperdicio.pdf), [G07](Selecionados/G07_Recuperacoes_Acumuladas.pdf).

Diferenças finais por percentual, calculadas dentro da mesma semente:
- 5% de lentos: acurácia -9.57 p.p. e redução do desperdício +10.24%.
- 25% de lentos: acurácia -4.01 p.p. e redução do desperdício +11.86%.
- 45% de lentos: acurácia +0.01 p.p. e redução do desperdício +15.53%.
- 65% de lentos: acurácia -4.35 p.p. e redução do desperdício +8.46%.

Tentativas avaliáveis / registradas para G08, por percentual e semente:
- 5%, semente 202: aprovadas 16/16, rejeitadas 37/37.
- 25%, semente 202: aprovadas 13/13, rejeitadas 41/41.
- 45%, semente 202: aprovadas 19/19, rejeitadas 35/35.
- 65%, semente 202: aprovadas 18/18, rejeitadas 38/38.

Linhas do tempo da Recuperação, semente 202, 5% de lentos.
- Linha_do_Tempo_Completa
- [Linha_do_Tempo_Ampliada](Linha_do_Tempo_Ampliada.png)
Atualização rastreada: `6e549140-3c29-4e0e-bb56-ce485b1cc83c`.

Com várias sementes, as curvas mostram médias e faixas de desvio padrão amostral. As diferenças são pareadas por semente; a acurácia usa somente avaliações observadas.
Nesta campanha há uma única semente, portanto os resultados são preliminares.
