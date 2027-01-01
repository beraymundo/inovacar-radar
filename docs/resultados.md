# Resultados das rodadas reais (E2)

Rodadas feitas em 2026-12-19 e 2026-12-20, por um agente executor, sem editar `src\` nem `tests\`. Código: etapas de mosaico e da primeira calibração com o código anterior ao commit d335fe9; calibração final, detecção, cruzamento, mapa, base atualizada e relatório com o código de d335fe9 (camada NBR para manchas grandes, calibração em 2 etapas, acurácia consistente com `detectar`, `base`, `relatorio`).

Linguagem: o que está aqui é "concordância com o PRODES/INPE" e "indício de perda". O PRODES mapeia só corte raso; perda menor, degradação e rebrota ficam fora da referência e contam como falso positivo. Nada abaixo é "desmatamento confirmado" nem foi conferido em campo.

## O que é medido e o que é estimativa

- **Medido, oficial na origem:** nº de cenas, % sem dado, tempos, hectares e contagens produzidos pelo próprio pipeline (arquivos `mosaico_*.json`, `acuracia.json`, `resumo.json`, `base_atualizada.json`), tamanhos em disco (soma dos arquivos). Pico de memória: amostrado a cada 30 s no processo e nos filhos; pode subestimar picos curtos.
- **Medido contra referência:** precisão, revocação e F1 por área (pixels de 10 m) contra o PRODES 2025 (referência do INPE), só dentro do município e onde há dado.
- **Estimativa minha / limitação:** (a) o PRODES não é verdade de campo; (b) a "taxa de alarme falso" do ES é apenas o complemento da precisão contra o PRODES, e qualquer área que o PRODES não marcou conta como alarme falso, mesmo que haja perda real; (c) o índice de defasagem é a perda detectada dividida pela vegetação nativa da base, não um erro oficial do MapBiomas; (d) o mapa `mapa.png` foi olhado por mim, sem conferência em imagem de alta resolução nem em campo.

## Resumo

| Rodada | Pasta | Cenas (antes/depois) | % sem dado | Perda (ha) | Polígonos | Imóveis com indício (total; alta/média/baixa) | Defasagem da base |
|---|---|---|---|---|---|---|---|
| Lagoa do Mato, validação (calibrada aqui) | `saidas\lagoa_do_mato\validacao` | 18 / 23 | 0,0 / 0,0 | 5.964,4 | 324 | 272; 83 / 97 / 92 | 2,747% |
| Lagoa do Mato, atual (2024 x 2026) | `saidas\lagoa_do_mato\atual` | 18 / 24 | 0,0 / 0,0 | 3.510,0 | 136 | 195; 68 / 57 / 70 | 1,617% |
| Santa Maria de Jetibá, validação (sem recalibrar) | `saidas\santa_maria_de_jetiba\validacao` | 54 / 57 | 0,0 / 0,0 | 24,7 | 14 | 21; 2 / 10 / 9 | 0,039% |
| Lagoa do Mato, validação, base WorldCover (sensibilidade) | `saidas\lagoa_do_mato_worldcover\validacao` | 18 / 23 (mosaicos copiados da rodada MapBiomas) | 0,0 / 0,0 | 6.033,6 | 334 | 273; 80 / 99 / 94 | 2,697% |

Limiares usados em todas as rodadas (calibrados só em Lagoa do Mato, validação, metade "calibração" do xadrez de blocos de 5 km): queda de NDVI 0,30; NDVI final máximo 0,50; camada de manchas grandes (>= 12 ha): queda de NBR 0,30 e NBR final máximo 0,20. Não foram recalibrados nas demais rodadas (`limiares_usados.json` registra a origem). Grade de Lagoa do Mato: 4.669 x 5.959 pixels de 10 m. Todas as rodadas tiveram 0,0% de pixel sem dado (mediana de 18 a 22 cenas válidas por pixel em Lagoa do Mato; 9 a 11 no ES).

Índice de defasagem da base: Lagoa do Mato validação, 5.964,4 ha de 217.113,0 ha de vegetação nativa da base = 2,747%; atual, 1,617%; ES, 24,7 de 63.168,3 ha = 0,039%; WorldCover, 6.033,6 de 223.697,1 ha = 2,697%. A rodada atual detecta menos que a de validação mesmo cobrindo um intervalo maior; causa investigada em 2026-12-20, ver o parágrafo "Por que a atual detecta menos" abaixo. Não tratar como "menos desmatamento em 2026".

## Concordância com o PRODES 2025 (por área, pixels de 10 m)

Área avaliada: 151.275,9 ha em Lagoa do Mato; 73.526,8 ha no ES. Referência PRODES em Lagoa do Mato: 6.032,8 ha.

### Lagoa do Mato, validação (MapBiomas 2024)

| Recorte | Precisão | Revocação | F1 | Previsto (ha) | Referência (ha) | Coincidência com o PRODES (ha) |
|---|---|---|---|---|---|---|
| **Teste** (metade do xadrez não usada na calibração) | 0,7549 | 0,7387 | 0,7467 | 2.859,0 | 2.921,8 | 2.158,2 |
| Calibração (metade usada para escolher limiares; otimista) | 0,7947 | 0,7932 | 0,7939 | 3.105,5 | 3.111,1 | 2.467,8 |
| Área toda (inclui a calibração) | 0,7756 | 0,7668 | 0,7712 | 5.964,4 | 6.032,8 | 4.626,0 |
| Área toda, sem os 2 maiores polígonos do PRODES (2.557,9 ha, 42%) | 0,6627 | 0,7568 | 0,7067 | 3.968,4 | 3.474,9 | 2.629,9 |
| Teste, sem os 2 maiores | 0,6915 | 0,7556 | 0,7221 | 2.271,2 | 2.078,4 | 1.570,4 |
| Calibração, sem os 2 maiores | 0,6243 | 0,7587 | 0,6849 | 1.697,2 | 1.396,5 | 1.059,5 |

O número a citar como acurácia honesta é o do **teste** (F1 0,747). O da área toda mistura os dados da calibração. Dentro da vegetação nativa da base, a revocação da área toda é 0,786 (teste 0,758).

Revocação por classe de tamanho do polígono PRODES (área toda; teste entre parênteses):

| Classe | Polígonos | Referência (ha) | Revocação |
|---|---|---|---|
| menor que 5 ha | 159 | 218,7 | 0,308 (0,354) |
| 5 a 50 ha | 102 | 935,2 | 0,532 (0,490) |
| maior que 50 ha | 21 | 4.879,0 | 0,832 (0,808) |

Ou seja, o radar concorda bem com o PRODES nas áreas grandes e pouco nas pequenas.

"Dentro da máscara": os números acima já são só dentro do município, onde há dado do Sentinel-2 e, para a revocação, dentro da vegetação da base (linha "revocação dentro da vegetação da base" acima). Não há outra máscara separada.

Comparação com o código anterior (mesma rodada, antes de d335fe9, `acuracia_codigo_antigo.json`, conferido em 20/12): no teste, F1 0,7025 (precisão 0,775, revocação 0,642); na calibração, F1 0,7634 (precisão 0,810, revocação 0,722); limiares 0,30 e 0,50 sem camada NBR, 5.172 ha e 264 imóveis. Na metade de teste, a camada NBR subiu a revocação de 0,64 para 0,74 e o F1 de 0,70 para 0,75, com precisão parecida (0,78 para 0,75). (Corrigido em 20/12: a versão anterior chamava o 0,7025 de F1 da calibração e comparava 0,64 do teste com 0,77 da área toda.)

### Lagoa do Mato, validação, base WorldCover (sensibilidade, mesmos limiares, sem recalibrar)

Mosaicos copiados da rodada MapBiomas (a base não entra no mosaico). `acuracia_sem_recalibrar.json` traz só o resultado da área toda, sem divisão teste x calibração.

| Recorte | Precisão | Revocação | F1 |
|---|---|---|---|
| Área toda | 0,7787 | 0,7788 | 0,7788 |
| Área toda, sem os 2 maiores | 0,6694 | 0,7782 | 0,7197 |

Por tamanho: menor que 5 ha, revocação 0,336; 5 a 50 ha, 0,603; maior que 50 ha, 0,832. O resultado é quase igual ao da base MapBiomas (F1 0,771 contra 0,779 na área toda), então o método não depende da escolha entre as duas bases nesta área. Não é um teste independente da calibração (os limiares saíram da rodada MapBiomas).

### Santa Maria de Jetibá, validação (limiares de Lagoa do Mato, sem recalibrar): taxa de alarme falso

Referência PRODES 2025 na área: 41,6 ha (45 polígonos, 43 menores que 5 ha, 2 de 5 a 50 ha, nenhum maior que 50 ha). O radar marcou 24,7 ha em 14 polígonos; 7,4 ha coincidem.

| Recorte | Precisão | Revocação | F1 |
|---|---|---|---|
| Área toda | 0,2991 | 0,1779 | 0,2231 |
| Sem os 2 maiores polígonos (8,1 ha removidos) | 0,1356 | 0,0812 | 0,1016 |

Interpretação: a taxa de alarme falso é o complemento da precisão, 70%, mas em termos absolutos são 17,3 ha de "alarme" em 73.527 ha avaliados (0,024% da área; 0,027% da vegetação da base, 63.168 ha). Foram 21 imóveis com indício (2 de prioridade alta), de 5.113 analisados. O PRODES do ES é quase todo de polígonos pequenos e o radar tem revocação baixa nessa classe, então o método quase não "enxerga" a perda real do ES (revocação 0,18). Conclusão honesta: **o radar não alarma em excesso em Mata Atlântica, mas também detecta pouco**; não se sustenta dizer que generaliza com a mesma qualidade do Cerrado. Com 43 polígonos pequenos como referência, o número é pouco robusto estatisticamente. Não conferi os 14 polígonos do ES em imagem.

### Lagoa do Mato, atual

Contra o PRODES 2025 e o PRODES 2026 preliminar, ver a seção "Teste temporal contra o PRODES 2026 preliminar" abaixo. Indícios: 3.510,0 ha em 136 polígonos; 2.850,3 ha dentro de imóveis do CAR e 659,7 ha fora; 195 imóveis com indício (68 alta, 57 média, 70 baixa).

**Por que a atual detecta menos (E2-02, investigado em 2026-12-20; contas minhas, aproximação em pixels de 10 m).** Os mosaicos base de validação e atual são idênticos (mesmas 18 cenas, mesmos valores nas bandas red, nir e swir22, diferença máxima 0), então a diferença vem do mosaico final. O de 2025 é escuro em todas as classes (NDVI médio da vegetação fora do PRODES 2025: 0,713 em 2024, 0,584 em 2025, 0,682 em 2026; pasto estável: 0,420, 0,334, 0,483), e o de 2026 volta ao nível de 2024. Nas áreas do PRODES 2025 com vegetação na base (5.883 ha), o NDVI vai de 0,776 (2024) a 0,363 (2025) e 0,557 (2026): 82% dos pixels ficam abaixo de 0,50 em 2025 e só 34% em 2026. Dos 5.964 ha da validação, 3.944 ha somem na atual, quase todos por falharem nas duas condições (queda de NDVI acima de 0,30 e NDVI final abaixo de 0,50). Dos hectares detectados, 77,6% caem no PRODES 2025 na validação e 55,6% na atual. Conclusão: a diferença é esperada num detector de duas datas (área limpa em 2025 que reverdece até 2026 sai do alerta) e não é defeito do mosaico; os 3.510 ha são "perda ainda não recuperada em 2026". O escurecimento de 2025 foi investigado depois (E2-03 em `docs\bugs.md`) e é sinal real, não artefato: offset e baseline são iguais nas cenas, S2A, S2B e S2C dão o mesmo valor, só a banda do vermelho sobe (padrão de planta sob estresse), e a chuva de novembro a abril de 2024/25 foi a menor de quatro anos na reanálise ERA5 (944 mm, aproximação de modelo, não pluviômetro). Por isso parte da detecção de 2025 pode ser vegetação seca; isso é coerente com os 814 ha "só 2025" fora do PRODES no teste temporal. Recomendação: declarar a diferença, não recalibrar, e, se for preciso capturar limpezas revegetadas, usar uma época intermediária (2025) com união das detecções (7.454 ha), em vez de "mínimo do NDVI". Detalhes e números em `docs\bugs.md` (E2-02) e `saidas\exp_atual\comparacao_validacao_atual.json`.

## Tempo, memória e disco

Todas as rodadas de mosaico correram em paralelo na mesma máquina (rede de cerca de 6,7 MB/s no total, 9,8 GB de RAM, cerca de 0,6 a 1,8 GB livres durante as rodadas). Os tempos de mosaico estão, portanto, inflados pela concorrência e pela rede; não use como tempo de produto.

| Rodada | Mosaico base | Mosaico final | Demais etapas (acurácia, detectar, cruzar, mapa, base, relatório) | Pico de memória do processo (amostrado) |
|---|---|---|---|---|
| Lagoa do Mato, validação, `executar --calibrar` | 7.406 s (2 h 3 min) | 9.137 s (2 h 32 min) | cerca de 60 s no `executar`; depois 243 s (acurácia recalibrada, novo código) + cerca de 45 s das demais | 0,9 GB (`executar`); 1,1 GB (acurácia) |
| Lagoa do Mato, atual | 11.949 s (3 h 19 min) | 12.106 s (3 h 22 min) | cerca de 40 s | 1,6 GB |
| Santa Maria de Jetibá, validação | 5.877 s | 5.761 s | cerca de 40 s | 1,9 GB |
| Lagoa do Mato, WorldCover | não refeito | não refeito | cerca de 55 s | pequeno (processos curtos, não amostrados) |

Total de relógio da rodada completa de Lagoa do Mato em `executar --calibrar`: 16.601 s (4 h 37 min), acima da estimativa inicial de 30 min a 2 h. Sozinha, sem as outras rodadas em paralelo, não medi. Rede e erro: nenhuma falha de rede nem falta de memória; não foi preciso reduzir blocos ou threads. A etapa de mosaico não imprime progresso, então não dá para dizer em que ponto está.

Disco (conferido em 2026-12-20): `dados\` 11 MB no total (Lagoa do Mato 5,3 MB, ES 4,7 MB). `saidas\` 2,18 GB no total, dos quais por área: `lagoa_do_mato` 977 MB (inclui `validacao_janela10km`, `validacao` e `atual`), `lagoa_do_mato_worldcover` 345 MB, `santa_maria_de_jetiba` 336 MB; o resto (cerca de 0,57 GB) são pastas `exp_*` de outros agentes. Cada par de mosaicos de Lagoa do Mato ocupa de 354 MB (validação) a 647 MB (atual); o mosaico da rodada atual é maior que o da validação para a mesma grade (323 MB contra 177 MB cada) porque foi gerado com a versão nova de `mosaico.py` (5 bandas em vez de 3, conforme `docs\bugs.md`). Total do projeto bem abaixo de 10 GB.

## O que os mapas mostram

- **Lagoa do Mato, validação:** a perda se concentra em quatro regiões, a maior no sudeste (bloco denso de talhões grandes e regulares, típico de abertura mecanizada para agricultura), outras no noroeste, no nordeste/leste e em faixas retilíneas na borda oeste. Há muitos pontos pequenos dispersos pelo centro. Faz sentido para uma área de expansão agrícola no Cerrado maranhense, e os polígonos grandes coincidem com a forma geométrica de desmatamento recente. Pontos isolados pequenos podem ser ruído ou queimada; a revocação baixa em polígonos menores que 5 ha (0,31 na área toda; 0,35 na metade de teste) mostra que o detector os trata mal. Nenhum polígono foi conferido em imagem de alta resolução.
- **Lagoa do Mato, WorldCover:** praticamente idêntico ao anterior, com um pouco mais de perda no oeste e no centro.
- **Lagoa do Mato, atual:** o bloco do sudeste e os do noroeste continuam, mas muito menos perda no nordeste/leste e no centro. Plausível em parte (talhões já abertos em 2024 não contam), mas a queda total frente à validação é inesperada (ver acima).
- **Santa Maria de Jetibá:** 14 manchas pequenas e esparsas, espalhadas pelo centro do município, uma na borda sudoeste e outra no leste, a maioria dentro ou junto de imóveis (21 imóveis com indício). Faz sentido visual para um alarme esparso numa área com pouca perda anual, mas não foram verificadas.
- Os mapas PNG mostram contorno de imóveis colorido por prioridade e perda em vermelho. Imóveis grandes com sobreposição (comum no CAR) aparecem sobrepostos; a soma por imóvel (6.293,6 ha) passa da perda total em imóveis (4.209,0 ha) por causa da sobreposição, o resumo já avisa.

## Produtos extras gerados

Em cada pasta de rodada (validação e atual de Lagoa do Mato, ES): `base_atualizada.tif` e `.json`, `relatorio.html`, `relatorio_anonimo.html` (gerado com `relatorio --anonimizar`, sem código de imóvel), `imoveis_prioridade_anonimizado.csv`. No WorldCover só `relatorio.html` completo. A etapa `relatorio --anonimizar` sobrescreve `relatorio.html`, então copiei o anônimo para `relatorio_anonimo.html` e rodei `relatorio` de novo; isso vale ser corrigido na CLI (ver `docs\bugs.md`).

## Teste temporal contra o PRODES 2026 preliminar

Feito em 2026-12-20 (item 6 de `docs\revisao_R1.md`). Tudo é cálculo meu sobre dados oficiais; números em `saidas\exp_prodes2026\resultado.json`, script `saidas\exp_prodes2026\analise.py`. Nenhum código de `src\` foi alterado (só chamei `inovacar.acuracia.rasterizar_referencia` e `metricas`, mesma convenção: pixels de 10 m, só dentro do limite do município, 151.275,9 ha).

**Referência.** PRODES 2026 do WFS do TerraBrasilis (classe `d2026`, 275 feições no retângulo, imagens de 2026-08-12), baixado de novo para `dados\prodes2026\prodes_cerrado_2020_2026.gpkg` (2,7 MB; o PRODES 2025 baixado antes não foi tocado e coincide: 282 feições, 7.672,4 ha nas duas cópias). **Dado preliminar**: o PRODES 2026 só vira oficial quando o INPE consolidar o ciclo; todos os números abaixo herdam essa ressalva. Dentro do município: PRODES 2025 = 6.048,8 ha; PRODES 2026 preliminar = 2.264,1 ha.

**Como ler.** Os limiares foram calibrados contra o PRODES 2025 (época 2024 x 2025); o PRODES 2026 não entrou em nenhuma calibração, então a medida contra ele é um teste temporal de verdade. As metades em xadrez (calibração e teste) só valem para o PRODES 2025; contra o 2026 elas não têm papel de calibração, e a medida honesta é a do município todo (as metades ficam no JSON só como conferência). O PRODES 2026 preliminar cobre ago/2025 a jul/2026; a detecção 2024 x 2026 junta as perdas de 2024-25 e 2025-26, por isso comparo também com PRODES 2025 e 2026 juntos.

### Concordância por área (município todo)

| Detecção | Referência | Precisão | Revocação | F1 | Previsto (ha) | Referência (ha) | Coincidência com o PRODES (ha) |
|---|---|---|---|---|---|---|---|
| Atual 2024 x 2026 (3.510,0 ha) | PRODES 2026 prelim. | 0,309 | 0,479 | 0,376 | 3.510,0 | 2.264,1 | 1.084,1 |
| Atual 2024 x 2026 | PRODES 2025 | 0,560 | 0,325 | 0,411 | 3.510,0 | 6.048,8 | 1.966,0 |
| Atual 2024 x 2026 | PRODES 2025 + 2026 prelim. | 0,869 | 0,367 | 0,516 | 3.510,0 | 8.312,3 | 3.049,8 |
| Produto (união, 7.453,6 ha) | PRODES 2026 prelim. | 0,147 | 0,483 | 0,225 | 7.453,6 | 2.264,1 | 1.094,3 |
| Produto | PRODES 2025 | 0,634 | 0,782 | 0,700 | 7.453,6 | 6.048,8 | 4.727,7 |
| Produto | PRODES 2025 + 2026 prelim. | 0,781 | 0,700 | 0,739 | 7.453,6 | 8.312,3 | 5.821,7 |

Leitura: contra o PRODES 2026 sozinho a precisão é baixa por construção, porque a detecção carrega também a perda de 2025, que não pertence ao ciclo 2026. Contra 2025 + 2026 o produto concorda com F1 de 0,74 (precisão 0,78, revocação 0,70). A detecção "atual" isolada (2024 x 2026) acha só 36,7% do que o PRODES marcou em 2025 + 2026, pois o NDVI de 2026 volta em parte das áreas (ver abaixo); por isso o produto usa a união. Nas metades em xadrez (só conferência): produto contra 2025 + 2026, calibração F1 0,747, teste F1 0,730; contra 2026 sozinho, teste F1 0,276.

### Produto por época de detecção (`epoca_deteccao`)

Hectares dentro do município, sobrepostos (pixels) ao PRODES. "Em nenhum" = fora do PRODES 2025 e do 2026 preliminar.

| Época | Polígonos | Área (ha) | No PRODES 2025 | No PRODES 2026 prelim. | Em 2025 ou 2026 | Em nenhum |
|---|---|---|---|---|---|---|
| Só 2025 | 290 | 2.253,4 | 1.429,4 (63,4%) | 9,9 (0,4%) | 1.439,2 (63,9%) | 814,2 (36,1%) |
| Só 2026 | 97 | 909,5 | 42,2 (4,6%) | 602,7 (66,3%) | 644,9 (70,9%) | 264,6 (29,1%) |
| 2025 e 2026 | 32 | 4.290,8 | 3.256,1 (75,9%) | 481,8 (11,2%) | 3.737,6 (87,1%) | 553,1 (12,9%) |

Nenhuma época cai em PRODES de 2020 a 2024 (a base já os tirou). Pergunta do item 6: dos 2.253 ha "só 2025", 1.439 ha (63,9%) estão no PRODES 2025 ou 2026, isto é, perda real segundo o INPE, quase toda no PRODES 2025 (o PRODES 2026 acrescenta só 9,9 ha). Os 814 ha restantes (36,1%) estão em nenhum dos dois: são o candidato a efeito de seca, de época mais escura em 2025 que se recuperou em 2026, mas também podem ser perda que o PRODES não mapeia (degradação, corte menor que a unidade mínima do PRODES, vegetação secundária) ou erro do radar; este teste não separa essas causas. Dos 909 ha "só 2026", 70,9% estão no PRODES (602,7 ha no 2026 preliminar, mais 42,2 ha no 2025); 29,1% não estão em nenhum, e como o PRODES 2026 é preliminar, parte disso pode entrar quando o INPE consolidar. Contagem por polígono com pelo menos metade da área em PRODES 2025 ou 2026: 64 de 290 (só 2025), 54 de 97 (só 2026), 27 de 32 (as duas).

Ressalvas: (1) PRODES 2026 preliminar; (2) "só 2025" significa não detectado em 2024 x 2026, não prova de seca; (3) F1 por pixel contra PRODES mede concordância, não desmatamento real; (4) o PRODES 2025 tem dois polígonos que somam 42% da sua área (`docs\dados.md`), e esta medida não os removeu; (5) as metades em xadrez não são independentes do PRODES 2025 para o produto.

## Santa Maria de Jetibá (ES), a ponte

Rodada de 23/12/2026 (versão 1.0.0), com o mapa de uso do solo do estado (IJSN, 2019-2020), de origem diferente do mapa da FBDS usado nos outros estados. A proposta juntou o PRODES de 2021 a 2025 e o radar do projeto; não há camada aberta do DETER para a Mata Atlântica. Saíram **104 manchas de 1 ha ou mais, com 177,5 ha**, ou 0,55% dos 32.288 ha de vegetação do mapa: 100 do PRODES (171,6 ha) e 4 só do radar (5,9 ha). Os quatro comandos (propor, revisar, aplicar e desfazer) rodaram até o fim. Num teste do programa com 17 manchas aceitas, 28,16 ha saíram da vegetação e os mesmos 28,16 ha entraram na área antropizada. As decisões foram de teste, não de analista.

## Santa Maria de Jetibá (ES), produto (união 2025 e 2026) e teste temporal

Origem: `saidas\santa_maria_de_jetiba\produto\resumo.json`, `uniao.json`, `perda.gpkg`, `imoveis_prioridade.gpkg` (gerados em 2026-12-20; épocas de origem: validação 2024 x 2025 e atual 2024 x 2026, limiares de Lagoa do Mato sem recalibrar). Números lidos dos arquivos; as somas por época são contas minhas sobre `perda.gpkg`.

- **Produto:** 24 polígonos de indício de perda, 44,12 ha no total; 34,43 ha dentro de imóveis do CAR e 9,69 ha fora; 44 imóveis com indício, de 5.079 analisados (prioridade: 2 alta, 19 média, 23 baixa).
- **Por época de detecção (área real dos polígonos, `perda.gpkg`):** 2025 = 9,24 ha (7 polígonos); 2025 e 2026 = 19,76 ha (7); 2026 = 15,12 ha (10); soma 44,12 ha.
- **Corrigido (BUG-13, 20/12):** o `resumo.json` trazia em `perda_por_epoca_deteccao_ha` a soma por imóvel (7,11 / 18,13 / 11,28 ha, só dentro de imóveis e com dupla contagem). Agora esse campo é o total real por época (9,24 / 19,76 / 15,12 ha, igual a `uniao.json`); a soma por imóvel ficou em `soma_perda_por_imovel_por_epoca_ha`.
- **Teste temporal contra o PRODES 2026 preliminar: NÃO FEITO, a referência não existe.** Consultei em 2026-12-20 o WFS do TerraBrasilis (`prodes-mata-atlantica-nb`, camada `yearly_deforestation`, o mesmo usado pelo código): o ano mais recente é 2025; baixei o retângulo de Santa Maria de Jetibá com `year>=2020` e vieram 582 feições de 2020 a 2025, nenhuma de 2026 (`dados\prodes2026_ma\prodes_ma_2020_2026.gpkg`; os 45 polígonos de 2025, 75,0 ha no retângulo, coincidem com a cópia anterior). O PRODES Mata Atlântica não tem produto preliminar de 2026 nessa fonte. Por isso não há precisão, revocação nem F1 do produto do ES contra 2025 + 2026, e não foi gravado `acuracia_temporal.json` para o ES. Medir o produto só contra o PRODES 2025 subestimaria a precisão por construção (as detecções de 2026 contariam como erro), então não calculei. A única concordância medida no ES continua sendo a da validação 2024 x 2025 (F1 0,22, ver acima).
- **Comparação com Lagoa:** no ES o produto é pequeno (44 ha em 73.527 ha avaliados na validação) e nenhuma conferência contra referência independente existe para 2025-2026. Não afirmar que o produto do ES "concorda com o PRODES".

## Itanhangá (MT), Amazônia: validação 2024 x 2025 (22/12/2026)

**O método, como está, não funcionou neste município.** Fica registrado como limitação.

Escolha do município, fixada antes de ver qualquer resultado: maior área de PRODES 2025 entre os municípios ao sul de 7°S, com retângulo de até 5.000 km² e pelo menos 95% dentro do bioma Amazônia. Área avaliada: 290.749,7 ha; referência: 964,4 ha. Mosaicos de junho a agosto, com 72 e 80 cenas e 0,0% sem dado.

| Rodada | Precisão | Revocação | F1 | Previsto (ha) | Referência (ha) | Coincidência com o PRODES (ha) |
|---|---|---|---|---|---|---|
| Limiares de Lagoa do Mato, sem recalibrar (área toda) | 0,000 | 0,000 | 0,000 | 125,7 | 964,4 | 0,0 |
| Recalibrado, metade de **teste** | 0,068 | 0,080 | 0,073 | 259,1 | 221,3 | 17,6 |
| Recalibrado, metade de calibração | 0,065 | 0,018 | 0,028 | 200,3 | 743,1 | 13,1 |

**Causa provável.** Dentro dos polígonos do PRODES 2025, o NDVI mediano caiu só de 0,81 para 0,73 entre os dois invernos (em Lagoa do Mato, de 0,79 para 0,34). A série data a data dos 6 maiores polígonos mostra por quê: em 5 deles o NBR caiu de cerca de 0,6 para perto de 0 entre agosto e outubro de 2024 e, em junho de 2025, já tinha voltado a cerca de 0,5. A comparação de um inverno com o seguinte não vê a perda que acontece logo depois da janela e fica verde de novo antes da próxima. São 6 polígonos olhados por satélite, sem conferência em campo.

**Teste exploratório: imagem do fim da seca.** Comparando junho a agosto de 2024 com setembro e outubro de 2024 (32 cenas, 0,0% sem dado):

| Rodada | Precisão | Revocação | F1 | Previsto (ha) | Referência (ha) | Coincidência com o PRODES (ha) |
|---|---|---|---|---|---|---|
| Limiares de Lagoa do Mato, sem recalibrar (área toda) | 0,082 | 0,536 | 0,142 | 6.324,1 | 964,4 | 516,8 |
| Recalibrado, metade de **teste** | 0,050 | 0,818 | 0,094 | 3.636,7 | 221,3 | 181,0 |

A imagem extra passa a ver a maior parte da área do PRODES, o que reforça a causa acima, mas marca muito mais do que ele. Cerca de 70% da área marcada fora do PRODES cai dentro de cicatriz de queimada do DETER/INPE (alertas de junho de 2024 a agosto de 2025). Para servir, essa passada precisaria separar fogo de corte. A ideia saiu desta mesma área: mesmo com número melhor, precisaria de outro município para ser confirmada. Não entra no produto.

**Consequência.** Os limiares e o intervalo de um ano valem para o que foi medido no Cerrado de Lagoa do Mato, e não devem ser levados para a Amazônia sem validação local.

## Acurácia por pontos (Olofsson)

Medida independente do PRODES, feita em 20/12/2026 (tarefa E3). Lagoa do Mato, época validação (2024 x 2025), estimador de Olofsson et al. (2014) estratificado pelo mapa de perda do radar.

**Como foi feito.** `amostrar` sorteou 100 pontos (semente 42): 50 no estrato "indício de perda", 30 em vegetação estável, 20 em "outros". Cada ponto virou um painel antes (2024) x depois (2025), 600 m de lado, em **falsa-cor** (SWIR2, NIR, vermelho; os mosaicos em cor natural não ficaram prontos em 1 h, o `rgb` estava lento com outras rodadas em paralelo). A rotulagem foi **às cegas**: os painéis foram regerados sem o estrato no título, com nomes de uma permutação aleatória; o mapa da permutação só foi aberto depois de gravar os 100 rótulos. Não consultei PRODES nem o mapa de perda durante a rotulagem. Rótulos: perda (vegetação nativa que virou solo exposto, lavoura ou pasto), sem_perda, incerto (mudança difusa de tom, sem contorno claro). Arquivos: `saidas\lagoa_do_mato\validacao\amostra\rotulos.csv`, `acuracia_pontos.json`.

**Rótulos:** 38 perda, 51 sem_perda, 11 incerto. Os incertos (10 no estrato perda, 1 em outros) são **excluídos** do cálculo pelo código.

| Medida | Valor | IC 95% |
|---|---|---|
| Exatidão global | 0,998 | 0,995 a 1,000 |
| Exatidão do usuário, perda (precisão) | 0,95 (38 de 40) | 0,88 a 1,00 |
| Exatidão do produtor, perda (revocação) | 1,00 | 1,00 a 1,00 |
| Área de perda estimada | 5.666 ha (EP 208 ha) | 5.258 a 6.074 ha |
| Área de perda no mapa | 5.964 ha | |
| Área total do município na amostra | 151.276 ha | |

**Leitura honesta.** A exatidão global e a do produtor são otimistas por construção: os estratos "estável" e "outros" são enormes e nenhum dos 49 pontos neles teve perda (revocação 1,00 vem de zero omissões em 49 pontos, o que com tamanho de amostra pequeno não exclui omissões raras, e o IC calculado pelo código é degenerado em 1,00). O número informativo é a precisão do estrato de perda. Sensibilidade (conta minha, aproximação): se os 10 incertos do estrato perda fossem sem_perda, a precisão cairia para 0,76 (38 de 50) e a área de perda para cerca de 4.530 ha; se fossem perda, subiria para cerca de 0,96 e cerca de 5.725 ha. Ou seja, a escolha de excluir os incertos pesa na precisão; mostrar o intervalo 0,76 a 0,95.

**Comparação com o PRODES 2025 nos mesmos pontos** (aqui só concordância no ponto, sem peso por área, nos 89 pontos não incertos):

| Rótulo (minha leitura) | PRODES 2025 sim | PRODES 2025 não |
|---|---|---|
| perda (38) | 32 | 6 |
| sem_perda (51) | 0 | 51 |

Concordância 83 de 89 (93%). Os 6 pontos que rotulei como perda e o PRODES 2025 não tem: possível desmatamento após julho/2025, abaixo da área mínima do PRODES, ou erro meu; não separei. Dos 11 incertos, 4 estão em polígono do PRODES 2025. Nenhum ponto de estável ou outros está em PRODES 2025.

**Ressalva obrigatória.** Rotulador único: um agente de IA (modelo de linguagem) olhando imagens Sentinel-2 de 10 m, falsa-cor, uma data por época. Não é verdade de campo, nem imagem de alta resolução, nem fotointérprete humano; o rótulo pode errar em borda de talhão, em pasto que já estava aberto e em mudança sazonal. Não houve segundo rotulador nem medida de concordância entre rotuladores. O mapa de perda e o PRODES não foram usados na rotulagem, mas o agente sabia que o objetivo era perda de vegetação entre 2024 e 2025. Dizer "conferência por amostra de pontos por um rotulador único", nunca "verificação de campo".

## Ponte: mapa de referência antes e depois, contra o MapBiomas (24/12/2026)

Lagoa do Mato, mapa da FBDS com imagens de 2013. As manchas propostas foram aplicadas em memória como se todas tivessem sido aceitas, sem revisão humana. Comparação com o MapBiomas 2024 (Coleção 10, 30 m, 122.129 ha de vegetação nativa), em grade de 10 m, por `scripts/comparar_mapbiomas.py`.

| Versão do mapa | Vegetação (ha) | Concordância | Omissão | Comissão | F1 |
|---|---|---|---|---|---|
| Original (2013) | 104.968 | 76,4% | 21,6% | 8,8% | 0,843 |
| Com PRODES até 2024 | 93.308 | 77,4% | 25,8% | 2,9% | 0,841 |

Omissão: vegetação do MapBiomas que o mapa não tem. Comissão: vegetação do mapa que o MapBiomas não vê.

| Dentro das manchas | ha | O MapBiomas 2024 também não vê vegetação |
|---|---|---|
| PRODES 2023 e 2024 | 4.190 | 81% |
| Até 2022 | 7.470 | 42,5% |
| Fora das manchas (controle) | 84.100 | 3% |

**Leitura.** Nas perdas recentes, os dois mapas concordam em 81%. No mapa inteiro, a concordância quase não muda: a comissão cai, e a omissão sobe. Nas perdas antigas, o MapBiomas vê vegetação em mais da metade da área; aplicar tudo sem revisão seria errado. A ferramenta deixa fora do aceite em lote as perdas sem registro nos últimos 2 anos; a regra é só de data e pega quase todas as de 2023 e 2024.

**Limites.** O MapBiomas é outro mapa, não verdade de campo, e não é independente: usa o PRODES no treinamento. Perdas de 2025 em diante não podem aparecer num mapa de 2024 e ficaram fora desta tabela. O MapBiomas de 10 m não foi testado, porque o arquivo não abre sem login.

## Ponte: 12 municípios sorteados do Maranhão (24/12/2026)

Método, tabela e limites em `docs/amostra_municipios.md`; script em `scripts/lote_ponte.py`. A perda registrada no PRODES de 2014 a 2025, em manchas de 1 ha ou mais, foi de 0% a 25,8% da vegetação do mapa da FBDS, com mediana de 9,6%. Lagoa do Mato (16,6%) fica acima de 10 dos 12. Na versão 1.1.0, 10 rodaram sem falha; na 1.1.1, os 12. Nada foi conferido em imagem, e a amostra não vale como medida do estado.

## Ponte: seis municípios vizinhos (24/12/2026)

Método, tabelas e limites em `docs/regiao_contigua.md`; script em `scripts/regiao_contigua.py`. Lagoa do Mato e os cinco municípios que fazem divisa com ela, um a um e como uma área só. A versão 1.2.1 rodou em 5 dos 6 e falhou na área unida; com a correção da 1.2.2, todos rodam. PRODES de 2014 a 2025 dentro da vegetação: 108.218 ha na soma e 108.240 ha na área unida. A diferença, de 21,6 ha (0,02%), vem da área mínima de 1 ha aplicada em cada município. Nenhuma área foi contada duas vezes. Não é sorteio nem medida do estado.

## Ponte: o aceite em lote e a exatidão (24/12/2026)

Método, tabelas e limites em `docs/exatidao_lote.md`; script em `scripts/exatidao_lote.py`. Nove municípios sorteados do Cerrado, contra o MapBiomas 2024, com F1 e um limiar de 0,001 fixados antes:

| Manchas aplicadas, até 2024 | F1 sobe | F1 desce | Sem efeito |
|---|---|---|---|
| Só as que o lote aceita | 0 | 0 | 9 |
| Todas, sem revisão | 3 | 5 | 1 |

O lote quase não muda o mapa até 2024, porque deixa fora as perdas sem registro nos últimos 2 anos. Aplicar todas reduz a comissão nos nove e aumenta a omissão nos nove. **O ganho de exatidão continua sem prova**, e o efeito da revisão uma a uma não foi medido.

## Ponte: a exatidão no Maranhão inteiro (31/12/2026)

A mesma medida, nos 124 municípios do Maranhão em que o Cerrado predomina, inclusive aqueles nove. Método escrito antes, tabelas e limites em `docs/exatidao_estado.md`; script em `scripts/conferir_estado.py`. Contra o MapBiomas 2024:

| Manchas aplicadas, até 2024 | F1 sobe | F1 desce | Sem efeito |
|---|---|---|---|
| Só as que o lote aceita | 3 | 0 | 121 |
| Todas, sem revisão | 45 | 60 | 19 |

Continua misto. **O ganho de exatidão continua sem prova.** No mesmo dia, o validador da Dataprev aprovou as duas camadas nos 217 municípios do estado.

## Ponte: primeira revisão por uma pessoa (31/12/2026)

Uma pessoa revisou as 60 manchas de uma amostra sorteada em 24/12/2026, em Lagoa do Mato: 30 com aviso de perda antiga e 30 sem. **É o autor do projeto, que não é analista do CAR**, num celular, sem treino e sem outra pessoa conferindo. Serve para testar a página, não para medir a qualidade das fontes nem o tempo de uma equipe estadual.

| | |
|---|---|
| Tempo por mancha | mediana de 3 s, média de 5,1 s, máximo de 28 s; cerca de 5 minutos no total |
| Aceitas / recusadas | 16 / 44 |
| Com aviso de perda antiga | 5 aceitas, 25 recusadas |
| Sem aviso | 11 aceitas, 19 recusadas |
| Motivos das recusas | sem mudança visível: 30; a vegetação voltou: 12; limite errado: 2 |
| Por fonte principal (aceitas / recusadas) | PRODES 15 / 29; DETER 1 / 6; radar 0 / 9 |

**O que o teste mostrou.** Várias perdas antigas foram recusadas como "sem mudança visível" embora o terreno apareça aberto nas duas imagens. Nesses casos as duas imagens são posteriores à perda, e o mapa de referência é anterior a elas: a falta de mudança entre as imagens não desmente a perda. A página perguntava pela mudança, quando devia perguntar se ainda há vegetação natural ali. Parte das recusas é, portanto, efeito da página, e **a taxa de recusa deste teste não deve ser usada**. A pergunta da página foi corrigida no mesmo dia.

O tempo também é otimista: três segundos bastam para olhar, não para uma decisão técnica com consequência. O tempo de uma analista continua sem medida.

## Pendências e observações

- Rodada atual com 41% menos hectares que a validação: investigado, ver parágrafo "Por que a atual detecta menos". Falta só decidir se entra a época intermediária 2025.
- Os mosaicos de Lagoa do Mato (validação) foram feitos antes da correção de BUG-02 (cenas por tile) e os de Santa Maria de Jetibá e atual depois, ou durante; o coordenador disse que o mosaico segue válido. Não refiz para comparar.
- O ES tem poucos polígonos de referência e quase todos pequenos; para medir alarme falso de forma robusta é preciso mais de um município de Mata Atlântica ou mais de um ano.
- A acurácia da área toda e a do teste divergem em poucos pontos; citar o teste.
- Arquivos de scripts e logs desta execução ficaram no diretório temporário da sessão, fora do projeto.
