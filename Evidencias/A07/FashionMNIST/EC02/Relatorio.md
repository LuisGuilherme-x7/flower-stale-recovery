# EC02 — Quantidade de ajudantes

O estudo varia Ajudantes (quantidade) e mantém os demais parâmetros do protocolo. Valores: [1, 2, 4, 6].
Execuções válidas: **4/4**. Sementes: [202].
Configuração comum: 20 clientes, 50 agregações, quorum 4,
taxa 0.01, momentum normal 0.9, recuperação 0.0,
distribuição Non-IID e avaliação a cada 10 agregações.

## Métricas finais

| Cenário | acuracia | loss | passos | desperdicio | desperdicio_pct | tempo_s | vazao | drop | mrt | utilizacao_media | recuperadas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 ajudante | 73.83 (n=1) | 0.68 (n=1) | 34018.00 (n=1) | 20945.00 (n=1) | 61.57 (n=1) | 153.70 (n=1) | 1.30 (n=1) | 54.18 (n=1) | 1.03 (n=1) | 91.19 (n=1) | 3.00 (n=1) |
| 2 ajudantes | 78.48 (n=1) | 0.57 (n=1) | 33396.00 (n=1) | 18636.00 (n=1) | 55.80 (n=1) | 162.55 (n=1) | 1.23 (n=1) | 51.31 (n=1) | 1.52 (n=1) | 88.82 (n=1) | 13.00 (n=1) |
| 4 ajudantes | 82.12 (n=1) | 0.47 (n=1) | 31942.00 (n=1) | 16295.00 (n=1) | 51.01 (n=1) | 162.41 (n=1) | 1.23 (n=1) | 45.50 (n=1) | 2.37 (n=1) | 80.18 (n=1) | 24.00 (n=1) |
| 6 ajudantes | 81.37 (n=1) | 0.50 (n=1) | 30862.00 (n=1) | 14330.00 (n=1) | 46.43 (n=1) | 169.47 (n=1) | 1.18 (n=1) | 40.80 (n=1) | 3.24 (n=1) | 63.76 (n=1) | 36.00 (n=1) |

## Contrastes descritivos

- Recuperação, 1 → 6, desperdicio: -31.58% (1 sementes emparelhadas).
- Recuperação, 1 → 6, mrt: +214.34% (1 sementes emparelhadas).
- Recuperação, 1 → 6, drop: -24.68% (1 sementes emparelhadas).

## Figuras selecionadas

![Trabalho desperdiçado (passos)](Selecionados/WASTED_WORK_por_parametro.png)

![Recuperações agregadas](Selecionados/EFFECTIVE_RECOVERIES_por_parametro.png)

![Utilização média da fila (%)](Selecionados/QUEUE_UTILIZATION_por_parametro.png)

![Tempo médio de resposta (s)](Selecionados/MRT_por_parametro.png)

## Métodos e limites

As bandas representam ± um desvio padrão amostral. Com uma observação, o desvio fica indefinido.
Em tempo e trabalho, a curva mantém o último valor observado dentro da interseção dos suportes de todas as séries
disponíveis. Em agregações, usam-se as versões observadas em comum. Os gráficos por parâmetro mostram os níveis
avaliados. N/A indica métrica indefinida, incluindo utilização da fila com zero vagas e cenários de descarte.
Passos pendentes e custos de drenagem aparecem separadamente nos CSVs. Os eventos brutos são referenciados pelo índice.

Painéis de escala idêntica por sobreposição: nenhum.
Gráficos sem suporte comum ou métrica definida: nenhum.
Resultados descritivos de simulação, sujeitos à ordem de chegada e à disponibilidade dos atores.

Dataset: FashionMNIST. CNN com entrada [1, 28, 28], 10 classes, 44426 parâmetros e 177704 bytes de parâmetros float32.

## Proveniência

Resultados reaproveitados: 0/4.



[Resultados individuais e cenários](Dados/Resultados_por_Semente.csv).

Resultados preliminares de uma única semente.
