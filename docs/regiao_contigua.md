# A ponte numa região contígua

## Método (fixado antes de qualquer resultado)

**Região.** Lagoa do Mato (MA), o município de exemplo do projeto, e todos os municípios que fazem divisa com ela. Regra da vizinhança: na malha municipal do IBGE (API de malhas, qualidade máxima), os contornos dos dois municípios têm em comum um trecho de comprimento maior que zero (tocar só num ponto não conta). Vale vizinho de qualquer estado. Nenhum município entra ou sai depois de calculada a lista. R1 é o centro; os demais, em ordem de código do IBGE, são R2 em diante.

**Configuração.** A mesma da amostra sorteada (`scripts/lote_ponte.py`): PRODES do ano seguinte ao das imagens do mapa, DETER Cerrado desde 01/08/2024, sem radar, projeção SIRGAS 2000 / UTM 23S. Bioma: o predominante. O ano das imagens é o lido na legenda do mapa da FBDS de cada município, antes de rodar.

**Execução.** Por município, um de cada vez: preparar, propor, aplicar com todas as manchas aceitas (ENSAIO, não é mapa revisado), validador oficial sobre a versão criada, desfazer. Qualquer erro é falha; o código em `src\` não é alterado.

**Região unida.** As mesmas etapas sobre um só território: limite igual à união dos limites municipais; mapa igual às camadas municipais empilhadas, sem dissolver nem ajustar; PRODES e DETER baixados de novo para a região inteira, pelas mesmas funções.

**Comparação.** (a) PRODES até 2025 dentro da vegetação, soma dos municípios contra região; (b) total proposto, por fonte; (c) hectares retirados no ensaio; (d) sobreposição e vazio entre os limites e entre os mapas vizinhos; (e) área contada duas vezes e área perdida entre as manchas, com a causa. Nenhuma tolerância é ajustada.

**Extrapolação.** Só a amostra sorteada de 12 municípios serve de base (a região não é sorteio). O que for extrapolado é marcado como estimativa.

## Desvios do método

- **R5 falhou na 1.2.1** e a região registrada falhou no mesmo ponto. O defeito foi corrigido no programa durante a tarefa (commit `2ae9cdc`), e R5 e a região inteira foram refeitos com a correção. Em R1 a R4 e R6 só a proposta foi gerada de novo com o código corrigido, e as cinco saíram iguais (mesmos identificadores e mesmos hectares, diferença zero). O `aplicar` deles não foi repetido.
- Na primeira passada o validador não rodou, por caminho errado no script da região. Em R1 a R4 e R6 a versão criada foi retomada, validada e desfeita de novo.
- O lote foi interrompido uma vez por falta de memória no notebook. Uma região sem R5, que começou a ser calculada antes da correção, foi abandonada sem resultado.
- A comparação foi reescrita para calcular por quadrados de uma grade (a primeira versão não terminava) e para reprojetar as propostas antes de medir. Nenhum resultado dela existia antes disso.
- A separação alerta a alerta, usada para achar a causa da diferença, foi detalhada depois de o método ser registrado.

## Quantos rodam

| Versão | Municípios sem falha | Região inteira |
|---|---|---|
| 1.2.1 publicada | **5 de 6** | falhou |
| 1.2.2, com a correção | **6 de 6** | sem falha |

"Sem falha" quer dizer propor, aplicar e desfazer (a versão atual volta a ser a `v0000`).

**Causa da falha.** No `propor`, a limpeza de franjas estreitas das manchas que não são do PRODES (aqui, do DETER) produzia um contorno que se cruzava, e a operação seguinte parava com `GEOSException: TopologyException`. O caso mínimo é um único polígono, válido, de 22 vértices e 0,53 ha.

## Por município

Um dos cinco vizinhos também está entre os 12 sorteados; juntando os dois testes e Lagoa do Mato, são 17 municípios diferentes no Maranhão.

Os seis mapas são de 2013 (legenda da FBDS) e são de Cerrado. "Perda registrada" é a parte da vegetação do mapa com registro no PRODES de 2014 a 2025, em manchas de 1 ha ou mais. Hectares e percentuais são cálculo nosso. R1 é o centro, e o valor dele repete o que já estava publicado no projeto.

| | Vegetação do mapa (ha) | Perda registrada (ha) | % | Manchas propostas (todas as fontes) | Proposta (ha) |
|---|---|---|---|---|---|
| R1 | 104.964 | 17.422 | 16,60 | 1.554 | 20.196 |
| R2 | 72.031 | 15.107 | 20,97 | 1.503 | 17.498 |
| R3 | 176.462 | 33.725 | 19,11 | 3.208 | 35.392 |
| R4 | 98.319 | 19.493 | 19,83 | 1.899 | 21.378 |
| R5 | 205.077 | 14.257 | 6,95 | 2.045 | 15.451 |
| R6 | 77.267 | 8.214 | 10,63 | 915 | 9.859 |
| Soma | 734.120 | 108.218 | 14,74 | 11.124 | 119.773 |

### Tempo e memória

Notebook com 10 GB de RAM, um município por vez, com outras tarefas rodando. Tempos de parede, em segundos; pico de memória do processo do `inovacar` ou do preparo, o maior entre as etapas.

| | preparar | propor | aplicar (ensaio) | validar | desfazer | soma | pico (MB) |
|---|---|---|---|---|---|---|---|
| R1 | 34 | 34 | 98 | 10 | 4 | 181 | 724 |
| R2 | 35 | 31 | 81 | 9 | 4 | 159 | 684 |
| R3 | 100 | 86 | 228 | 17 | 5 | 435 | 1.750 |
| R4 | 28 | 20 | 71 | 8 | 4 | 130 | 527 |
| R5 | 82 | 91 | 329 | 16 | 12 | 529 | 1.846 |
| R6 | 15 | 10 | 30 | 7 | 3 | 66 | 407 |
| **Total dos 6** | | | | | | **1.500 (25 min)** | 1.846 |
| Região inteira | 75 | 226 | 840 | 39 | 9 | 1.189 (20 min) | 2.946 |

O preparo depende da rede. O da região inteira é o da primeira passada: baixa PRODES e DETER, mas não a FBDS, porque o mapa é o empilhamento dos seis. O preparo de R5 também é o da primeira passada. A memória do validador, que roda à parte, não foi medida. A comparação descrita abaixo não faz parte da ponte e não entra nos tempos.

## Alertas que cruzam a divisa

Os limites municipais não se sobrepõem nem deixam vão (a soma das áreas é igual à área da união, 1.084.488 ha). Os seis mapas também não se sobrepõem.

| PRODES 2014 a 2025 dentro da vegetação | Soma dos municípios | Região inteira | Diferença |
|---|---|---|---|
| Hectares | 108.218,44 | 108.240,07 | **-21,63** |
| Manchas | 9.749 | 9.717 | +32 |

- **Área contada duas vezes: nenhuma** (0 ha em manchas de dois municípios).
- **Área perdida na soma: 21,6 ha**, ou 0,02% do total.
- **Causa: a área mínima de 1 ha é aplicada município a município.** 106 alertas do PRODES têm vegetação em mais de um município (3.647 ha na região, 3.625 ha na soma). Em 49 deles, o pedaço de um dos lados ficou abaixo de 1 ha e foi descartado; esses pedaços somam 21,61 ha. Na região inteira o alerta não é cortado, e o pedaço fica. Todos os alertas com diferença (47) são dos que cruzam a divisa.
- O número de manchas é maior na soma porque um alerta cortado pela divisa pode virar uma mancha de cada lado.

| Todas as manchas propostas | Soma (ha) | Região (ha) | Manchas (soma / região) |
|---|---|---|---|
| PRODES, todos os anos | 116.149,19 | 116.171,54 | 10.546 / 10.513 |
| DETER | 3.623,66 | 3.623,75 | 578 / 578 |

No ensaio de `aplicar`, os seis municípios retiram 119.772,87 ha, e a região, 119.795,31 ha: **22,44 ha** ficam como vegetação nos mapas municipais e saem no mapa da região. O contrário é 0,02 ha.

A vegetação dos mapas difere em 0,23 ha entre a soma (734.119,71) e a região (734.119,93). A origem provável é o recorte de cada mapa no seu limite antes da reprojeção; não foi conferido.

**Para um órgão:** processar a região como uma área só evita a perda na divisa. Processar por município e juntar perde os pedaços menores que 1 ha.

## Validador oficial

Validador de bases do Sicar da Dataprev, chamado como programa à parte sobre a versão criada em cada município e na região.

- Camada a camada (`VEGETACAO_ATUAL` e `AREA_ANTROPIZADA`): **aprovadas nos seis municípios e na região**.
- A base como um todo: **reprovada nos sete casos**, por três regras, todas de camada ausente (`AREA_CONSOLIDADA`, `HIDROGRAFIA`, `VEGETACAO_2008`), com cinco avisos. As bases de demonstração são parciais.
- O resultado vale para as camadas produzidas por um ensaio, com tudo aceito. Passar no validador não mede se o mapa está certo.

## Os 217 municípios do Maranhão

**Atualização de 26/12/2026:** o estado já rodou, em menos de 2 h 40 min num servidor de 4 núcleos (`docs/estado_inteiro.md`). A estimativa abaixo, feita antes, era para o notebook, um município por vez.

**Medido:** os 12 municípios da amostra sorteada (`docs\amostra_municipios.md`), somando preparar, propor e aplicar. Média 105 s, mediana 61 s, de 12 a 394 s. Preparar e propor são da versão 1.1.0; aplicar, da 1.1.1.

**Estimado** (um município por vez, neste notebook, sem revisão humana):

| Conta | Tempo |
|---|---|
| Média da amostra x 217 | 6,3 h |
| Faixa da média (reamostragem da própria amostra, 95%) | 3,1 a 10,5 h |
| Proporção à área municipal (amostra) | 6,9 h |
| Proporção à área, usando só os seis vizinhos | cerca de 12 h |

A estimativa principal é de **6 a 7 horas** de máquina. A última linha não é sorteio: são municípios escolhidos pela vizinhança, mostrada para indicar quanto o número muda se o resto do estado se parecer com eles. A mediana x 217 (3,7 h) subestima, porque poucos municípios grandes concentram o tempo.

Ficam de fora: validar e desfazer (nos seis, 16 s por município em média, o que daria cerca de 1 h), as imagens para a revisão, a revisão pela pessoa (não medida) e a junção dos resultados. A memória não limitou nenhuma rodada, mas o pico de um município grande passou de 2 GB na amostra. Processar o estado inteiro como uma área só não foi testado, e o programa carrega as camadas na memória.

## Limites

- Uma região, seis municípios, todos de Cerrado e com mapa de 2013. Não vale como medida do estado.
- Sem radar e sem imagens: nenhuma mancha foi conferida visualmente. O PRODES registra perda, não a situação atual da vegetação nem se houve autorização.
- O `aplicar` aceita tudo. Não é mapa revisado.
- Não foi testada a mistura de mapas de anos diferentes ou de dois fusos UTM numa mesma região.

## Como refazer

    .venv\Scripts\python.exe scripts\vizinhos_ibge.py > saidas\regiao_ma\vizinhos.json
    .venv\Scripts\python.exe scripts\regiao_contigua.py

Precisa de `saidas\amostra_ma\sorteio.json` (gerado por `scripts\lote_ponte.py --sortear`) e do validador em `dados\validador_oficial\`. Retoma de onde parou. Os nomes dos municípios ficam só em `saidas\regiao_ma\resumo.csv`. Eles foram deixados fora da tabela porque perda registrada não diz nada sobre autorização; a regra acima permite a qualquer pessoa refazer a conta.
