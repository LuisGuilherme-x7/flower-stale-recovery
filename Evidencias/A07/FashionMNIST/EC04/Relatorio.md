# EC04 · Funcionamento da arquitetura semissíncrona

Resultados calculados a partir dos eventos do servidor, clientes e fila. Os caminhos e as configurações efetivas estão em [config.json](config.json).

| Política | Ajudantes de referência | Semente | Obsoletas | Encaminhadas | Tentativas concluídas / enviadas | Aproximaram / avaliáveis | Aprovadas | Agregadas após recuperação | Pendentes encaminhadas | Passos de recuperação | Passos desperdiçados | Acurácia final (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Recover | 1 | 202 | 246 | 16 | 27 / 28 | 26 / 27 | 4 | 3 | 3 | 540 | 20945 | 73.83 |
| Recover | 2 | 202 | 232 | 32 | 54 / 56 | 54 / 54 | 13 | 13 | 3 | 1080 | 18636 | 78.48 |
| Recover | 4 | 202 | 202 | 64 | 108 / 112 | 107 / 108 | 25 | 24 | 4 | 2160 | 16295 | 82.12 |
| Discard | 4 | 202 | 260 | 0 | 0 / 0 | 0 / 0 | 0 | 0 | 0 | 0 | 22131 | 77.63 |
| Recover | 6 | 202 | 184 | 90 | 147 / 153 | 147 / 147 | 36 | 36 | 6 | 2940 | 14330 | 81.37 |

Tentativas concluídas são respostas do ajudante recebidas até o corte. Encaminhamento e aprovação contam IDs distintos. Pendências ficam fora das perdas definitivas. Os passos desperdiçados excluem pendências e drenagem. A conservação dos IDs e dos passos foi validada.
A ocupação mantém o último estado registrado entre eventos. Cada linha é encerrada no próprio corte quando há uma semente. Com várias sementes, as faixas mostram desvio padrão amostral no suporte comum.
As razões Recent foram derivadas dos valores registrados. O conjunto de referências elegíveis foi reconstituído pela última chegada de cada cliente, na versão da decisão e com a janela Recent efetiva. Proximidade cosseno descreve o modelo em relação à versão comparada e não demonstra ganho de acurácia por si só.

A distância por tentativa e os rastreios de um caso usam a semente 202 da referência.
Os clientes registram `training_seconds` para o treino, `artificial_seconds` para o atraso artificial e `tempo_servidor_s` para o intervalo de despacho a resposta. O recebimento pelos clientes não tem timestamp próprio. A linha do tempo mostra o despacho observado pelo servidor.

Comparação pareada disponível para as sementes [202]. Figuras C01 a C03 em `Comparacao_Descarte`.
- Semente 202: +4.49 p.p. de acurácia, +5836 passos desperdiçados evitados e +88 descartes a menos.

Resultados preliminares de uma semente.

## Figuras selecionadas

- [G03_Recuperacoes_Agregadas](Selecionados/G03_Recuperacoes_Agregadas.png) ([PDF](Selecionados/G03_Recuperacoes_Agregadas.pdf))
- [G06_Trabalho_Desperdicado](Selecionados/G06_Trabalho_Desperdicado.png) ([PDF](Selecionados/G06_Trabalho_Desperdicado.pdf))
- [G04_Distancia_Cosseno](Selecionados/G04_Distancia_Cosseno.png) ([PDF](Selecionados/G04_Distancia_Cosseno.pdf))
- [G08_Fluxo_da_Recuperacao](Selecionados/G08_Fluxo_da_Recuperacao.png) ([PDF](Selecionados/G08_Fluxo_da_Recuperacao.pdf))
