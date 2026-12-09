# EC03 — Capacidade da fila

O estudo varia Capacidade da fila (vagas) e mantém os demais parâmetros do protocolo. Valores: [0, 2, 4, 8].
Execuções válidas: **4/4**. Sementes: [202].
Configuração comum: 20 clientes, 50 agregações, quorum 4,
taxa 0.01, momentum normal 0.9, recuperação 0.0,
distribuição Non-IID e avaliação a cada 10 agregações.

## Métricas finais

| Cenário | acuracia | loss | passos | desperdicio | desperdicio_pct | tempo_s | vazao | drop | mrt | utilizacao_media | recuperadas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 vagas na fila | 75.40 (n=1) | 0.69 (n=1) | 34361.00 (n=1) | 22435.00 (n=1) | 65.29 (n=1) | 173.25 (n=1) | 1.15 (n=1) | 57.08 (n=1) | 0.25 (n=1) | N/A | 0.00 (n=1) |
| 2 vagas na fila | 75.39 (n=1) | 0.65 (n=1) | 33964.00 (n=1) | 19873.00 (n=1) | 58.51 (n=1) | 186.86 (n=1) | 1.07 (n=1) | 52.78 (n=1) | 1.71 (n=1) | 87.21 (n=1) | 9.00 (n=1) |
| 4 vagas na fila | 81.05 (n=1) | 0.51 (n=1) | 33956.00 (n=1) | 20116.00 (n=1) | 59.24 (n=1) | 179.61 (n=1) | 1.11 (n=1) | 52.09 (n=1) | 2.31 (n=1) | 92.94 (n=1) | 13.00 (n=1) |
| 8 vagas na fila | 77.45 (n=1) | 0.63 (n=1) | 33739.00 (n=1) | 18613.00 (n=1) | 55.17 (n=1) | 185.66 (n=1) | 1.08 (n=1) | 50.70 (n=1) | 3.40 (n=1) | 92.66 (n=1) | 7.00 (n=1) |

## Contrastes descritivos

- Recuperação, 0 → 8, desperdicio: -17.04% (1 sementes emparelhadas).
- Recuperação, 0 → 8, mrt: +1271.58% (1 sementes emparelhadas).
- Recuperação, 0 → 8, drop: -11.18% (1 sementes emparelhadas).

## Figuras selecionadas

![Espera média na fila (s)](Selecionados/QUEUE_WAITING_TIME_por_parametro.png)

![Descarte (%)](Selecionados/DROP_por_parametro.png)

![Recuperações agregadas](Selecionados/EFFECTIVE_RECOVERIES_por_parametro.png)

![Tempo médio de resposta (s)](Selecionados/MRT_por_parametro.png)

## Métodos e limites

As bandas representam ± um desvio padrão amostral. Com uma observação, o desvio fica indefinido.
Em tempo e trabalho, a curva mantém o último valor observado dentro da interseção dos suportes de todas as séries
disponíveis. Em agregações, usam-se as versões observadas em comum. Os gráficos por parâmetro mostram os níveis
avaliados. N/A indica métrica indefinida, incluindo utilização da fila com zero vagas e cenários de descarte.
Passos pendentes e custos de drenagem aparecem separadamente nos CSVs. Os eventos brutos são referenciados pelo índice.

Painéis de escala idêntica por sobreposição: Trabalho (passos), Utilização média da fila (%).
Gráficos sem suporte comum ou métrica definida: nenhum.
Resultados descritivos de simulação, sujeitos à ordem de chegada e à disponibilidade dos atores.

Dataset: FashionMNIST. CNN com entrada [1, 28, 28], 10 classes, 44426 parâmetros e 177704 bytes de parâmetros float32.

## Proveniência

Resultados reaproveitados: 1/4.

- EC03_Fila_2_Seed202 — Teste_Comparativo_Lentos_40pct_Recover_Seed202

[Resultados individuais e cenários](Dados/Resultados_por_Semente.csv).

Resultados preliminares de uma única semente.
