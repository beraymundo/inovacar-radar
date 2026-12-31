# O aceite em lote aproxima o mapa do MapBiomas?

Em 31/12/2026, a mesma medida foi repetida nos 124 municípios do Maranhão em que o Cerrado predomina: `docs/exatidao_estado.md`.

## Método (escrito em 24/12/2026, antes de qualquer resultado)

**Pergunta.** Aplicando ao mapa da FBDS só as manchas que a página de revisão deixa aceitar em lote, o mapa se aproxima do MapBiomas 2024?

**Regra do lote, lida no código.** Em `ponte_revisao.py`, o botão "Aceitar as pendentes deste filtro" aceita as manchas pendentes visíveis, menos as que têm o aviso `pode_ter_voltado`. É a única exclusão: `so_deter`, `so_radar` e `prodes_preliminar` entram. Em `ponte_proposta.py`, o aviso é dado quando a data mais recente entre as fontes que sustentam a mancha é de 2 anos ou mais antes do dia em que a proposta foi gerada. Para as propostas usadas aqui (23 e 24/12/2026), o limite é 23 ou 24/12/2024. A página traz até 100 manchas por vez; supõe-se que a pessoa repete o lote até acabar. A importação do CSV não refaz essa checagem: a regra vale pela página.

**O que já era conhecido ao escrever isto.** Da proposta de Lagoa do Mato, foi vista a contagem de manchas e hectares por ano, fonte e aviso (nenhuma comparação com mapa). Pela regra, o PRODES 2024 (imagens até cerca de julho de 2024) também leva o aviso. Expectativa: até 2024, sobram poucas manchas elegíveis, as que têm DETER ou radar recente por cima, e a variante do lote deve ficar perto do original.

**Municípios.** Lagoa do Mato (que originou a pergunta, mostrada à parte) e os nove de Cerrado da amostra sorteada: A1, A2, A5 a A11. A mediana e a contagem de quantos sobem ou descem são dos nove.

**Variantes, todas sobre o mapa original e sem revisão humana.**

| Variante | Manchas retiradas da vegetação |
|---|---|
| original | nenhuma |
| todas até 2024 | `prodes_ano` até 2024 |
| lote até 2024 | `prodes_ano` até 2024 e sem `pode_ter_voltado` |

A situação gravada na proposta (aceita, recusada, pendente) é ignorada. Manchas sem PRODES ou com PRODES de 2025 em diante ficam fora das duas variantes. O PRODES do ano N cobre de cerca de agosto de N-1 a julho de N: o de 2024 cabe num mapa de 2024; o de 2025 começa em agosto de 2024 e fica fora inteiro, mesmo a parte que o MapBiomas 2024 poderia ver.

**Régua principal.** MapBiomas 2024, Coleção 10, 30 m (espelho já registrado em `dados.md`). Vegetação nativa: classes 3, 4, 5, 6, 11, 12, 49, 50. Grade de 10 m em SIRGAS 2000 / UTM do município, vizinho mais próximo, dentro do limite municipal; ficam fora os pixels sem dado (0) e não observados (27).

**Segunda régua.** ESA WorldCover 2021, 10 m. Retrata 2021, então as variantes são cortadas em `prodes_ano` até 2021 (o PRODES 2021 vai até cerca de julho de 2021). Vegetação nativa: classes 10, 20, 90 e 95, a mesma definição já usada no projeto. Campo (30) fica fora, porque mistura pasto e campo nativo; isso pesa no Cerrado. A classe de árvores (10) não separa mata nativa de plantada.

**Medidas.** Por município: hectares de vegetação de cada variante e da régua, concordância, omissão, comissão e F1. Omissão: vegetação da régua que o mapa não tem. Comissão: vegetação do mapa que a régua não vê. "Aproximar" é o F1 subir em relação ao original; a concordância é informada junto. Mudança de F1 menor que 0,001, para mais ou para menos, é tratada como sem efeito prático.

**Diagnóstico secundário.** Dentro da vegetação do mapa, quanto a régua principal não vê como vegetação nativa em três grupos: manchas até 2024 elegíveis, manchas até 2024 não elegíveis e o restante.

**Controle.** Antes da medida: rodar `scripts/comparar_mapbiomas.py` e reproduzir a tabela atual de Lagoa do Mato; e o script novo precisa dar os mesmos números para "original" e "todas até 2024". Se não bater, parar.

**Limites declarados de antemão.** O MapBiomas não é verdade de campo e usa o PRODES no treinamento, então não é independente: concordar nas manchas recentes é em parte circular. O WorldCover não usa legenda nem método do projeto, mas também é um mapa; a independência dele em relação ao PRODES não foi conferida. Os mapas têm legendas, resoluções e datas diferentes. Nada foi conferido em imagem.

## Resultado

**Não.** Com só as manchas que o lote aceita até 2024, o mapa fica praticamente igual ao original: nos nove municípios e em Lagoa do Mato, o F1 muda menos que 0,001. O lote retira 565 ha nos nove somados, contra 75.536 ha de "todas até 2024" (em Lagoa do Mato, 576 ha contra 11.660 ha). Isso decorre da regra, como o método previa: "antiga" é perda de 2 anos ou mais, e em dezembro de 2026 isso inclui quase todo o PRODES até 2024.

### Controle

`comparar_mapbiomas.py`, sem alteração, reproduziu a tabela publicada de Lagoa do Mato (original: 104.968 ha, 76,4%, 21,6%, 8,8%, F1 0,843; PRODES até 2024: 93.308 ha, 77,4%, 25,8%, 2,9%, F1 0,841). O script novo deu os mesmos valores.

### Quantos sobem e quantos descem, nos nove

Pelo limiar de F1 fixado no método (0,001). Em concordância, pelo sinal.

| Comparação | Régua | F1 sobe | F1 desce | Sem efeito | Concordância sobe / desce / igual | Mediana da mudança de F1 |
|---|---|---|---|---|---|---|
| lote x original | MapBiomas | 0 | 0 | 9 | 2 / 6 / 1 | -0,0001 |
| todas x original | MapBiomas | 3 | 5 | 1 | 8 / 1 / 0 | -0,0015 |
| lote x original | WorldCover | 0 | 0 | 9 | 0 / 7 / 2 | -0,00004 |
| todas x original | WorldCover | 2 | 6 | 1 | 6 / 3 / 0 | -0,0027 |

### Leitura

- **Lote.** Não aproxima nem afasta. Nenhuma mudança de concordância passa de 0,14 ponto.
- **Todas até 2024.** O resultado é misto. A comissão cai nos nove (mediana de 6,3 pontos no MapBiomas) e a omissão sobe nos nove (3,0 pontos), o que é esperado de uma ferramenta que só retira. A concordância sobe em 8 (mediana 1,2 ponto), mas o F1 sobe em 3 e desce em 5. Com o WorldCover, o F1 desce em 6.
- **O que o lote deixa de fora.** Nas manchas não elegíveis, o MapBiomas não vê vegetação nativa em 46% a 91% da área (sem contar o A2, com 6 ha), contra 3% a 23% no restante do mapa. Ou seja, o lote deixa de fora áreas em que o MapBiomas discorda do mapa de 2013 muito mais que no resto. Ele também vê vegetação em boa parte delas, e é por isso que a decisão uma a uma continua fazendo sentido. Esta leitura é em parte circular.
- **As elegíveis até 2024 são poucas e sem padrão**: de 13% a 87% sem vegetação no MapBiomas, sobre 19 a 576 ha.


### MapBiomas 2024 (manchas até 2024)

| Município | Régua (ha) | Variante | Manchas | Vegetação do mapa (ha) | Concordância | Omissão | Comissão | F1 |
|---|---|---|---|---|---|---|---|---|
| Lagoa | 122.129 | original | 0 | 104.968 | 76,40% | 21,64% | 8,83% | 0,8428 |
| Lagoa | 122.129 | todas | 1.146 | 93.308 | 77,38% | 25,81% | 2,90% | 0,8411 |
| Lagoa | 122.129 | lote | 39 | 104.392 | 76,54% | 21,79% | 8,50% | 0,8433 |
| A1 | 222.697 | original | 0 | 176.624 | 67,66% | 33,91% | 16,67% | 0,7372 |
| A1 | 222.697 | todas | 2.649 | 145.062 | 71,12% | 38,47% | 5,54% | 0,7452 |
| A1 | 222.697 | lote | 29 | 176.497 | 67,66% | 33,94% | 16,65% | 0,7371 |
| A2 | 13.936 | original | 0 | 5.828 | 61,61% | 69,22% | 26,39% | 0,4341 |
| A2 | 13.936 | todas | 3 | 5.822 | 61,62% | 69,23% | 26,35% | 0,4341 |
| A2 | 13.936 | lote | 0 | 5.828 | 61,61% | 69,22% | 26,39% | 0,4341 |
| A5 | 42.027 | original | 0 | 35.850 | 69,30% | 26,72% | 14,09% | 0,7909 |
| A5 | 42.027 | todas | 643 | 30.830 | 69,90% | 32,31% | 7,73% | 0,7809 |
| A5 | 42.027 | lote | 8 | 35.818 | 69,27% | 26,78% | 14,09% | 0,7906 |
| A6 | 47.688 | original | 0 | 28.643 | 56,52% | 58,00% | 30,08% | 0,5247 |
| A6 | 47.688 | todas | 854 | 21.932 | 59,02% | 62,86% | 19,24% | 0,5088 |
| A6 | 47.688 | lote | 7 | 28.622 | 56,52% | 58,03% | 30,07% | 0,5246 |
| A7 | 67.901 | original | 0 | 55.876 | 75,09% | 28,55% | 13,18% | 0,7839 |
| A7 | 67.901 | todas | 1.150 | 48.338 | 76,33% | 33,12% | 6,06% | 0,7813 |
| A7 | 67.901 | lote | 13 | 55.849 | 75,08% | 28,58% | 13,17% | 0,7837 |
| A8 | 419.627 | original | 0 | 146.591 | 46,09% | 72,82% | 22,20% | 0,4029 |
| A8 | 419.627 | todas | 1.558 | 134.330 | 47,13% | 73,51% | 17,24% | 0,4014 |
| A8 | 419.627 | lote | 11 | 146.566 | 46,09% | 72,83% | 22,20% | 0,4028 |
| A9 | 104.828 | original | 0 | 106.286 | 81,61% | 11,86% | 13,07% | 0,8753 |
| A9 | 104.828 | todas | 1.124 | 97.459 | 83,41% | 14,84% | 8,40% | 0,8826 |
| A9 | 104.828 | lote | 27 | 106.015 | 81,71% | 11,92% | 12,91% | 0,8758 |
| A10 | 20.022 | original | 0 | 20.726 | 81,57% | 26,50% | 28,99% | 0,7223 |
| A10 | 20.022 | todas | 192 | 18.802 | 84,12% | 27,39% | 22,68% | 0,7489 |
| A10 | 20.022 | lote | 1 | 20.683 | 81,62% | 26,53% | 28,87% | 0,7228 |
| A11 | 44.674 | original | 0 | 40.348 | 70,11% | 28,35% | 20,66% | 0,7530 |
| A11 | 44.674 | todas | 366 | 38.661 | 69,89% | 30,40% | 19,58% | 0,7462 |
| A11 | 44.674 | lote | 5 | 40.328 | 70,10% | 28,37% | 20,65% | 0,7529 |
| Mediana dos nove | | original | | soma 616.772 | 69,30% | 28,55% | 20,66% | 0,7372 |
| Mediana dos nove | | todas | | soma 541.236 | 69,90% | 33,12% | 17,24% | 0,7462 |
| Mediana dos nove | | lote | | soma 616.207 | 69,27% | 28,58% | 20,65% | 0,7371 |

### WorldCover 2021 (manchas até 2021)

| Município | Régua (ha) | Variante | Manchas | Vegetação do mapa (ha) | Concordância | Omissão | Comissão | F1 |
|---|---|---|---|---|---|---|---|---|
| Lagoa | 124.300 | original | 0 | 104.968 | 79,97% | 19,97% | 5,23% | 0,8678 |
| Lagoa | 124.300 | todas | 739 | 99.294 | 79,96% | 22,25% | 2,67% | 0,8644 |
| Lagoa | 124.300 | lote | 26 | 104.778 | 79,95% | 20,06% | 5,16% | 0,8676 |
| A1 | 245.914 | original | 0 | 176.624 | 70,43% | 33,60% | 7,55% | 0,7729 |
| A1 | 245.914 | todas | 1.775 | 157.926 | 69,51% | 38,01% | 3,47% | 0,7550 |
| A1 | 245.914 | lote | 9 | 176.594 | 70,42% | 33,61% | 7,55% | 0,7728 |
| A2 | 13.799 | original | 0 | 5.828 | 63,27% | 67,66% | 23,43% | 0,4547 |
| A2 | 13.799 | todas | 3 | 5.822 | 63,28% | 67,67% | 23,37% | 0,4547 |
| A2 | 13.799 | lote | 0 | 5.828 | 63,27% | 67,66% | 23,43% | 0,4547 |
| A5 | 38.813 | original | 0 | 35.850 | 74,43% | 21,29% | 14,78% | 0,8184 |
| A5 | 38.813 | todas | 446 | 32.254 | 75,50% | 25,19% | 9,98% | 0,8171 |
| A5 | 38.813 | lote | 3 | 35.843 | 74,43% | 21,30% | 14,78% | 0,8183 |
| A6 | 55.414 | original | 0 | 28.643 | 55,75% | 57,47% | 17,72% | 0,5607 |
| A6 | 55.414 | todas | 603 | 24.213 | 55,37% | 61,76% | 12,47% | 0,5323 |
| A6 | 55.414 | lote | 2 | 28.635 | 55,75% | 57,48% | 17,71% | 0,5607 |
| A7 | 69.565 | original | 0 | 55.876 | 76,80% | 27,75% | 10,04% | 0,8014 |
| A7 | 69.565 | todas | 761 | 51.547 | 76,96% | 30,73% | 6,52% | 0,7957 |
| A7 | 69.565 | lote | 4 | 55.867 | 76,80% | 27,76% | 10,04% | 0,8013 |
| A8 | 319.514 | original | 0 | 146.591 | 67,23% | 59,22% | 11,12% | 0,5591 |
| A8 | 319.514 | todas | 1.024 | 139.055 | 67,51% | 60,13% | 8,38% | 0,5556 |
| A8 | 319.514 | lote | 2 | 146.589 | 67,23% | 59,22% | 11,12% | 0,5591 |
| A9 | 113.787 | original | 0 | 106.286 | 71,52% | 21,21% | 15,65% | 0,8148 |
| A9 | 113.787 | todas | 758 | 100.669 | 72,73% | 22,92% | 12,87% | 0,8180 |
| A9 | 113.787 | lote | 11 | 106.267 | 71,51% | 21,22% | 15,65% | 0,8147 |
| A10 | 27.842 | original | 0 | 20.726 | 78,20% | 36,81% | 15,12% | 0,7244 |
| A10 | 27.842 | todas | 153 | 19.265 | 79,52% | 37,98% | 10,37% | 0,7331 |
| A10 | 27.842 | lote | 0 | 20.726 | 78,20% | 36,81% | 15,12% | 0,7244 |
| A11 | 45.120 | original | 0 | 40.348 | 71,45% | 27,52% | 18,94% | 0,7653 |
| A11 | 45.120 | todas | 160 | 39.540 | 71,39% | 28,45% | 18,35% | 0,7626 |
| A11 | 45.120 | lote | 1 | 40.339 | 71,44% | 27,53% | 18,94% | 0,7652 |
| Mediana dos nove | | original | | soma 616.772 | 71,45% | 33,60% | 15,12% | 0,7653 |
| Mediana dos nove | | todas | | soma 570.291 | 71,39% | 37,98% | 10,37% | 0,7550 |
| Mediana dos nove | | lote | | soma 616.688 | 71,44% | 33,61% | 15,12% | 0,7652 |

### Diagnóstico: onde a régua principal não vê vegetação nativa

| Município | Elegíveis até 2024: ha | % sem vegetação | Não elegíveis até 2024: ha | % sem vegetação | Restante: % sem vegetação |
|---|---|---|---|---|---|
| Lagoa | 576 | 68,2% | 11.084 | 55,7% | 2,9% |
| A1 | 127 | 49,0% | 31.435 | 67,9% | 5,5% |
| A2 | 0 | sem manchas | 6 | 67,9% | 26,3% |
| A5 | 32 | 19,8% | 4.988 | 53,4% | 7,7% |
| A6 | 21 | 41,4% | 6.691 | 65,6% | 19,2% |
| A7 | 27 | 30,4% | 7.511 | 58,9% | 6,1% |
| A8 | 25 | 12,9% | 12.236 | 76,7% | 17,2% |
| A9 | 271 | 76,7% | 8.556 | 64,2% | 8,4% |
| A10 | 42 | 87,3% | 1.881 | 90,8% | 22,7% |
| A11 | 19 | 40,4% | 1.667 | 45,6% | 19,6% |

## Análise posterior (feita depois dos números, não estava no método)

- **O lote no total da proposta.** Contando também 2025 em diante, que não entra na comparação, o lote aceita 9.730 de 20.867 ha em Lagoa do Mato, 3.898 de 35.392 ha no A1 e 4.826 de 13.386 ha no A9. A ferramenta aceita em lote principalmente perda recente, que nenhuma das duas réguas pode ver.
- **Lagoa do Mato, PRODES 2023 e 2024.** É o recorte em que o MapBiomas concordava em 81% (4.190 ha). Cerca de 383 ha dele são elegíveis; o restante leva o aviso de perda antiga.
- **Por que sobram elegíveis até 2024.** Pelo código, um alerta mais recente sobre a mesma mancha (DETER, radar ou outro polígono do PRODES) renova a data. Não foi conferido mancha a mancha.

## O que é circular

O MapBiomas usa o PRODES no treinamento, e as manchas comparadas são do PRODES. A queda de comissão e o diagnóstico das manchas são em parte o mesmo dado visto duas vezes. O radar (só em Lagoa do Mato) só rodou onde o MapBiomas 2024 via vegetação.

## O que não foi verificado

- Nada foi conferido em imagem nem em campo.
- A revisão humana, que é o uso previsto, não foi simulada.
- A independência do WorldCover em relação ao PRODES.
- O efeito de gerar a proposta em outra data. Gerada antes, mais manchas até 2024 seriam elegíveis; o resultado vale para propostas geradas em dezembro de 2026.
- Perdas de 2025 em diante, DETER e radar: sem régua posterior.
- Municípios de Amazônia, e Cerrado fora do Maranhão.
- As diferenças de legenda pesam muito em alguns municípios (no A8, o MapBiomas vê quase o triplo da vegetação do mapa; no WorldCover, mais que o dobro). A causa não foi investigada.

## Como refazer

    python scripts\comparar_mapbiomas.py saidas\lagoa_do_mato\ponte\proposta.gpkg <saida.json>
    python scripts\exatidao_lote.py
    python -m pytest tests\test_exatidao_lote.py

Um processo por município, com retomada (o que já está em `saidas\exatidao_lote` é pulado). Precisa dos dados e propostas de `lote_ponte.py` e de Lagoa do Mato. Cerca de 5 minutos no total com os downloads; pico de memória de 1.420 MB (A8), os demais até 705 MB.

## Fontes e downloads

Acesso em 24/12/2026, sem conta. Recortes pelo retângulo de cada município em `dados\exatidao_lote\` (25 MB em disco), pelas funções de `inovacar.fontes`.

| Fonte | Camada | Licença | Tamanho |
|---|---|---|---|
| Source Cooperative (espelho do MapBiomas), `.../mapbiomas_brazil_2024.tif` | Coleção 10, 2024, 30 m | CC BY-SA 4.0 declarada no espelho | 3,7 MB |
| ESA WorldCover, `esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/` | 2021, 10 m | CC BY 4.0 | 22 MB |

Conferido: nas duas réguas, os pixels com dado cobrem 100% da área de cada município (diferença menor que 0,01%), e a vegetação do mapa na grade difere da área vetorial da amostra em no máximo 0,12%. Para Lagoa do Mato foram usados os arquivos já existentes.
