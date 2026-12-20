# Defeitos conhecidos (revisao offline do commit 47dff2c)

Revisao do testador em 2026-12-19, so com dados sinteticos. Cada defeito tem um teste `xfail(strict=True)` em `tests\test_borda_*.py`: quando o defeito for corrigido o teste passa de `xfail` para `XPASS` e a CI avisa para tirar a marca. Numeros de linha referem-se a 47dff2c. Gravidade: ALTA (numero errado no resultado entregue), MEDIA (quebra ou distorce em dado real plausivel), BAIXA (borda rara ou aviso faltando).

## Resumo

Conferido em 2026-12-20 contra `git log`, e `pytest -q` (164 passed, 1 deselected; nenhum `xfail` restante em `tests\`). Defeitos em aberto: nenhum. Os numeros de linha abaixo valem para 47dff2c.

| Id | Gravidade | Onde | Efeito | Estado | Commit |
|---|---|---|---|---|---|
| BUG-01 | BAIXA | mosaico.py:97-99 | reflectancia > 3,2767 da a volta no int16 | corrigido | d335fe9 |
| BUG-02 | MEDIA | mosaico.py:149-150 | cenas de uma tile nublada cortadas por completo | corrigido | d335fe9 |
| BUG-03 | MEDIA | cruzamento.py:45 e :68 | imovel sem geometria derruba o cruzamento | corrigido | 911a2d8 |
| BUG-04 | MEDIA | cruzamento.py:45 e :68 | imovel com espinho vira GeometryCollection | corrigido | 911a2d8 |
| BUG-05 | BAIXA | cruzamento.py:23 | prioridade alta por fragmento minusculo | corrigido (piso em hectares) | 911a2d8 |
| BUG-06 | MEDIA | deteccao.py:71 x :108 | perda ligada so na diagonal some na vetorizacao | corrigido | d335fe9 |
| BUG-07 | BAIXA | deteccao.py:112 | `vetorizar` com CRS em graus devolve vazio | corrigido | d335fe9 |
| BUG-08 | BAIXA | deteccao.py:139-140 | CRS do mosaico final nao conferido | corrigido | d335fe9 |
| BUG-09 | MEDIA | acuracia.py:93 | calibracao sem sinal escolhe o canto da grade | corrigido (erro) | d335fe9 |
| BUG-10 | MEDIA | acuracia.py:36 | sem coluna de ano, referencia vira todos os anos | corrigido (erro) | d335fe9 |
| BUG-11 | BAIXA | acuracia.py:35 e :104 | ano nulo no PRODES derruba a acuracia | corrigido | d335fe9 |
| BUG-12 | MEDIA | acuracia.py:174 | acuracia ignora queda_nbr e area minima | corrigido | d335fe9 |
| E2-01 | BAIXA | relatorio/mapa `--anonimizar` | sobrescrevia relatorio.html e mapa.html | corrigido (relatorio_anonimo.html, mapa_anonimo.html) | 144ebe0 |
| E2-02 | observacao | rodada atual x validacao | atual detecta menos (3.510 contra 5.964 ha) | explicado, nao e defeito; decisao: uniao das epocas | 5bd8968, f662c2a |
| E2-03 | observacao | mosaico de 2025 | escuro em todas as classes | explicado: sinal real (ano seco); opcao `--ajuste-controle` e aviso de ano atipico | b352065, ed33bfa |
| T3-1 a T3-7 | ALTA a BAIXA | README, cli.py, relatorio.py | falhas da reproducao em clone limpo (download no README, erro claro sem dados, janela pequena, caminho local, anonimizacao, contagem de imoveis) | corrigidos | ebbe09a |
| BUG-13 | MEDIA | cruzamento.py (`perda_por_epoca_deteccao_ha`) | total por epoca no resumo era soma por imovel (so dentro de imoveis, dupla contagem) | corrigido (2026-12-20), sem commit | - |

## ALTA

Nenhum encontrado. Hectares estao em projecao metrica nos pontos testados (cruzar reprojeta imoveis e perda para o EPSG da area; rasterizar_referencia reprojeta o PRODES; a grade 10 m alinha com o COG do Sentinel-2 e com a cobertura em graus a 30 m, erro de centroide < 0,3 pixel e de area < 2%).

## MEDIA

### BUG-06 perda ligada so na diagonal some
- Onde: `deteccao.py:71` (`ndimage.label` com estrutura 3x3, 8-conectado) e `deteccao.py:108` (`rasterio.features.shapes`, 4-conectado por padrao, com a area minima aplicada em :113).
- Entrada: duas manchas retangulares de 6x10 pixels (0,6 ha cada) que se tocam so no vertice, dentro da vegetacao nativa.
- Esperado: 1,2 ha de perda no vetor (o raster `perda.tif` mantem os 120 pixels).
- Obtido: `limpar_ruido` mantem (componente de 120 px >= 100), `vetorizar` separa em dois poligonos de 0,6 ha e descarta os dois; `perda.gpkg` e o cruzamento ficam sem essa perda, mas `perda.tif` a mostra. Inconsistencia entre raster e vetor.
- Correcao sugerida: `shapes(..., connectivity=8)` ou rotular em 4-conectado em `limpar_ruido`.
- Teste: `test_borda_deteccao.py::test_manchas_ligadas_so_pela_diagonal_nao_somem_na_vetorizacao`.

### BUG-03 [CORRIGIDO 2026-12-19] imovel com geometria nula derruba `cruzar`
- Onde: `cruzamento.py:45` (`apply(make_valid)` devolve None) e `:68` (`gpd.overlay`).
- Entrada: `imoveis` com uma linha de geometria `None` (o WFS do Sicar pode devolver registros assim; nos dados atuais baixados nao ha, 0 de 6657).
- Esperado: imovel ignorado (ou contado em `n_imoveis_sem_geometria`), resto processado.
- Obtido: `TypeError: geom_type does not support nan`.
- Teste: `test_borda_cruzamento.py::test_imovel_com_geometria_nula_e_ignorado`.

### BUG-04 [CORRIGIDO 2026-12-19] `make_valid` devolve GeometryCollection e o overlay quebra
- Onde: `cruzamento.py:45` e `:68`.
- Entrada: poligono com "espinho" (aresta que volta sobre si mesma), erro comum de digitalizacao.
- Esperado: perda de 1 ha atribuida ao imovel (so a parte poligonal conta).
- Obtido: `TypeError: geom_type does not support GeometryCollection`; o cruzamento inteiro do municipio falha por um imovel.
- Correcao sugerida: apos `make_valid`, extrair so as partes poligonais (`shapely.get_parts` e filtrar `Polygon`/`MultiPolygon`) e descartar nulos e vazios.
- Teste: `test_borda_cruzamento.py::test_imovel_com_espinho_vira_geometrycollection_e_nao_quebra`.

### BUG-02 selecao de cenas corta tiles inteiras
- Onde: `mosaico.py:149-150`.
- Entrada: municipio que cruza duas tiles MGRS; a tile A tem muitas cenas com pouca nuvem e a B tem poucas e mais nubladas (12 de A com 1 a 12% e 3 de B com 50%, `max_cenas=10`).
- Esperado: pelo menos uma cena (idealmente as melhores N) por tile que cobre a area.
- Obtido: as 10 de A; B fica sem nenhuma cena, o mosaico fica sem dado (NaN) na parte da area dela, e isso so aparece em `pct_pixels_sem_dado`.
- Observacao: Lagoa do Mato e Santa Maria de Jetiba cabem em 1 a 2 tiles; vale conferir `n_cenas` por tile no relatorio de cada mosaico.
- Teste: `test_borda_mosaico.py::test_buscar_cenas_representa_todas_as_tiles`.

### BUG-10 `filtrar_ano` sem coluna de ano devolve tudo
- Onde: `acuracia.py:36` (e `:32` quando `ano is None`, mesmo efeito).
- Entrada: PRODES sem coluna `year/ano/ano_prodes/YEAR`, ou `prodes_ano` ausente na configuracao.
- Esperado: erro claro (nao da para escolher o ano).
- Obtido: todos os anos do PRODES (2008 a 2025) viram a "referencia de 1 ano"; precisao despenca e revocacao sobe sem aviso. `anteriores` devolve vazio no mesmo caso, entao a base tambem nao e limpa.
- Teste: `test_borda_acuracia.py::test_filtrar_ano_sem_coluna_de_ano_nao_devolve_tudo_em_silencio`.

### BUG-09 calibracao sem referencia escolhe o canto da grade
- Onde: `acuracia.py:86-95` (`melhor_f1 = -1.0`, `f1 > melhor_f1`).
- Entrada: metade de calibracao sem nenhum poligono do PRODES (comum em janela pequena ou em municipio quase sem corte).
- Esperado: limiares padrao documentados ou erro/aviso no relatorio.
- Obtido: todos os F1 valem 0, vence o primeiro da grade: queda 0,15 e NDVI final 0,40, gravado em `limiares.json` e reaproveitado em `--limiares` para outras areas.
- Teste: `test_borda_acuracia.py::test_calibracao_sem_referencia_nao_escolhe_canto_da_grade_em_silencio`.

### BUG-12 acuracia e `detectar` aplicam limiares diferentes
- Onde: `acuracia.py:89` e `:174` (`detectar_perda` sem `nbr_base/nbr_final`, e sem `area_min_ha`) contra `cli.py:100-103` (com NBR e `--area-min-ha`).
- Entrada: `--limiares` de um arquivo com `queda_nbr` diferente de nulo, ou `--area-min-ha` diferente de 1.
- Esperado: a acuracia mede a mesma previsao que `detectar` grava.
- Obtido: acuracia ignora o NBR e a area minima; o numero declarado nao corresponde ao `perda.gpkg`. Hoje a calibracao so produz `queda_nbr=None`, entao so aparece com arquivo de limiares editado ou com `--area-min-ha`.
- Teste: `test_borda_acuracia.py::test_avaliar_respeita_queda_nbr_dos_limiares_recebidos`.

## BAIXA

### BUG-11 ano nulo no PRODES
- `acuracia.py:35` e `:104`: `astype(int)` levanta `IntCastingNaNError` se uma linha tem ano nulo. Esperado: ignorar linhas sem ano. Teste: `test_filtrar_ano_com_ano_nulo_nao_quebra`.

### BUG-01 volta do int16 na gravacao do mosaico
- `mosaico.py:97-99`: `np.round(x * 10000).astype(int16)` sem limitar. Reflectancia de 4,0 (DN 40000, valido em uint16) grava -25536 e le como -2,55. Esperado: saturar em 3,2767 ou virar nodata. Raro (pixels saturados ja saem pelo SCL 1), mas o efeito e um NDVI absurdo em vez de NaN. Teste: `test_gravar_cog_reflectancia_alta_nao_da_a_volta`.

### BUG-07 `vetorizar` aceita CRS em graus
- `deteccao.py:112`: area em graus quadrados, todos os poligonos caem no filtro de 1 ha, devolve vazio e so um `UserWarning` do geopandas. Esperado: `ValueError` para CRS nao metrico. Hoje o fluxo da CLI sempre passa o CRS metrico do mosaico, entao e protecao para uso como biblioteca. Teste: `test_vetorizar_recusa_crs_geografico`.

### BUG-08 CRS do mosaico final nao e conferido
- `deteccao.py:139-140`: so compara `transform` e `shape`. Final em outra zona UTM com o mesmo transform e aceito. Teste: `test_preparar_entradas_recusa_crs_diferente`.

### BUG-05 [CORRIGIDO 2026-12-19] prioridade "alta" sem piso em hectares
- `cruzamento.py:23`: `perda_pct >= 20` basta. Fragmento de 0,02 ha na borda de um imovel de 0,08 ha vira "alta", acima de imoveis com 4,9 ha de perda. Esperado: piso em hectares (por exemplo, so contar `perda_pct` se `perda_ha >= 0,5`). Decisao de produto; marcado como defeito porque a lista priorizada e a entrega. Teste: `test_prioridade_alta_nao_vem_de_fragmento_minusculo`.

## Observacoes sem teste (decisao ou risco, nao defeito de codigo)

- Independencia calibracao x teste: o xadrez de 5 km separa pixels, mas os dois maiores poligonos do PRODES (42% da area) ocupam blocos dos dois lados, e `limpar_ruido` roda no raster inteiro; a F1 de teste continua otimista. A linha "sem os 2 maiores" ja mitiga; declarar no texto.
- Avaliacao com area menor que um bloco (`bloco_m` maior que a janela): toda a area vira calibracao, `teste_resumo` vem com `None` e a CLI imprime `None` sem explicar. Passa, nao e invencao de numero, mas falta aviso.
- Mascara de nuvem sem dilatacao: borda e halo de nuvem (SCL 7 e 2 ficam validos) sobrevivem a mediana quando ha poucas cenas; conferir `mediana_cenas_validas_por_pixel` no relatorio antes de confiar.
- Memoria: raster de Lagoa do Mato tem ~4670 x 5960 px (27,8 milhoes). Mosaico de 3 bandas ~330 MB por epoca; o pico fica em `avaliar` (30 combinacoes de limiares, cada uma com `label` int32 e varios bool/float32) e `preparar_entradas` (dois mosaicos em float32 mais indices), estimado entre 2 e 4 GB: cabe nos 10 GB. O mosaico passa a ter 5 bandas na copia de trabalho atual de `mosaico.py` (alteracao nao commitada de outro agente): +66% de memoria nas leituras, ainda ok.
- A copia de trabalho de `src\inovacar\mosaico.py` (nao commitada, de outro agente) tem linha com 112 colunas (:240) que faz `ruff check` falhar com E501; os testes novos passam com essa copia.

### BUG-E2-01 [CORRIGIDO 2026-12-20: relatorio --anonimizar grava relatorio_anonimo.html e mapa --anonimizar grava mapa_anonimo.html] (achado pelo executor das rodadas reais, 2026-12-20) `relatorio --anonimizar` sobrescreve `relatorio.html`
- Reproduzir: `inovacar relatorio --config config\lagoa_do_mato.yaml --epoca atual` e depois com `--anonimizar`: os dois gravam `saidas\...\relatorio.html`, o segundo apaga o primeiro. Esperado: nome diferente (por exemplo `relatorio_anonimo.html`), como ja acontece com `imoveis_prioridade_anonimizado.csv`.

### Observacao E2-02 (investigada em 2026-12-20): rodada `atual` de Lagoa do Mato detecta menos que a de validacao
- Sintoma: 3.510 ha (atual, 2024 x 2026) contra 5.964 ha (validacao, 2024 x 2025), mesmos limiares (queda NDVI > 0,30, NDVI final < 0,50).
- **Hipotese "mosaicos base diferentes": descartada.** Os dois `mosaico_base.tif` usam as mesmas 18 cenas (mesma lista), mesma grade (4669 x 5959, 10 m), 0% sem dado, e as 3 primeiras bandas (red, nir, swir22, mediana) sao identicas pixel a pixel (diferenca maxima 0,0; NDVI e NBR identicos). A atual tem 2 bandas extras (NDVI e NBR no percentil 25), que o `detectar` nao usa (`indices()` le so as bandas 0 a 2). Refazer o mosaico base com o codigo atual nao muda nada.
- **Causa: o mosaico final.** Calculos meus (aproximacao, pixels de 10 m, saidas em `saidas\exp_atual\comparacao_validacao_atual.json`):
  - NDVI medio de vegetacao nativa fora das areas PRODES 2025: 2024 = 0,713; 2025 = 0,584; 2026 = 0,682. Floresta: 0,732 / 0,606 / 0,702. Savana: 0,604 / 0,456 / 0,578. Pastagem (MapBiomas 15): 0,420 / 0,334 / 0,483. Ou seja, o mosaico de 2025 e escuro em todas as classes (queda de 0,08 a 0,15 contra 2024, tambem em pasto) e o de 2026 volta ao nivel de 2024. Reflectancia em pasto estavel (red/swir22): 2024 0,105/0,210; 2025 0,125/0,243; 2026 0,086/0,193. O motivo do escurecimento de 2025 nao foi investigado (seca, fogo, ou diferenca de processamento das cenas; nao testado).
  - Nas areas PRODES 2025 com vegetacao na base (5.883 ha): NDVI 2024 = 0,776; 2025 = 0,363; 2026 = 0,557. Com NDVI final < 0,50: 82% dos pixels em 2025, 34% em 2026. Com queda > 0,30: 79% em 2025, 29% em 2026. Parte dessa subida e o "verde geral" de 2026 (+0,10 em vegetacao intacta), parte e rebrota/pasto nas areas limpas (+0,19).
  - Da perda da validacao (5.964 ha), 3.944 ha (66%) somem na atual; 2.020,9 ha ficam; a atual acrescenta 1.489,2 ha novos. Dos 3.944 ha que somem: 3.459 ha falham nas duas condicoes (queda <= 0,30 e NDVI final >= 0,50), 290 ha so na queda, 35 ha so no NDVI final, 160 ha passam nas duas e saem na limpeza (abertura 3x3 e 1 ha). NDVI medio desses pixels: base 0,771; 2025 0,358; 2026 0,628.
  - Concordancia por pixel com o PRODES 2025 (total 7.289,6 ha): validacao 77,6% dos hectares detectados caem no PRODES (4.626,0 ha, 63,5% do PRODES); atual 55,6% (1.953,0 ha, 26,8% do PRODES). Uniao das duas: 7.453,6 ha, 4.712,6 ha no PRODES (so +87 ha sobre a validacao), precisao 63,2%.
  - Regra "minimo do NDVI entre 2025 e 2026" (teste, mesmos limiares): 7.544 ha, 4.721 ha no PRODES. Quase igual a uniao: nao recupera nada que a validacao ja nao pegasse no PRODES e aumenta area fora dele.
- **Veredito:** nao e defeito de codigo nem de mosaico base. A diferenca e esperada para um detector de duas datas: area desmatada em 2025 que reverdece ate jun-ago 2026 (rebrota, pasto, ano mais verde) deixa de passar do limiar. O numero da validacao tambem pode estar inflado por 2025 escuro (parte da queda de NDVI em 2025 e regional), embora 77,6% da area detectada caia no PRODES. Os 3.510 ha devem ser lidos como "perda ainda nao recuperada em 2026", nao como menos desmatamento.
- **Recomendacao:** (1) nao refazer o mosaico base; (2) declarar a diferenca nos textos e no relatorio da rodada atual; (3) se o produto precisar capturar limpezas de 2025 revegetadas, acrescentar ao fluxo uma epoca intermediaria (2025) e marcar cada poligono com a epoca em que apareceu (uniao 2025/2026), em vez de trocar a regra por minimo; (4) comparar 2025 e 2026 contra um controle estavel (NDVI medio em vegetacao nao alterada) antes de qualquer calibracao, porque 2025 destoa; (5) nao recalibrar limiares na atual (sem referencia PRODES 2026). Nao alterei `src\`.

### Observacao E2-03 (investigada em 2026-12-20): o mosaico de 2025 escuro em todas as classes e artefato ou sinal real?
- **Conclusao: sinal real (estresse hidrico da vegetacao em 2025), nao artefato de processamento.** Nenhuma correcao de codigo e necessaria no `mosaico.py`. Ha uma consequencia metodologica para o detector (ver "Proposta"). Nao alterei `src\` nem `saidas\`.
- **1. Metadados e tratamento do offset.** Contas minhas sobre os JSON e sobre o STAC Earth Search (tile 23MPP, jun a ago de cada ano, consulta de 2026-12-20):
  - Mosaico final de validacao (2025): 23 cenas (8 S2A, 9 S2B, 6 S2C); mosaico final atual (2026): 24 cenas (7 S2A, 8 S2B, 9 S2C); base (2024): 18 cenas, so S2A e S2B (o S2C comecou a ser usado em 2025).
  - `earthsearch:boa_offset_applied` = True em **todos** os itens do tile nos tres anos (2024, 2025 e 2026), e o `raster:bands[].offset` de `nir` e -0,1 em todos. `mosaico.py` (`_Cena._vrt`) trata a propriedade assim: True vira deslocamento 0, ausente/falso usa o offset do asset. Nos tres anos o ramo e o mesmo, logo **nao ha mistura de cenas com e sem offset em 2025**.
  - Processing baseline por periodo (STAC): 2024 mistura 05.10 (jun, cedo) e 05.11; 2025 todas 05.11; 2026 todas 05.12. Os tres baselines sao posteriores ao 04.00 (que introduziu o offset de +1000 no DN), entao nao ha troca de regra de offset. A mudanca 05.10 para 05.11 coincide com o mes dentro de 2024, por isso nao serve de teste isolado (ver abaixo).
- **2. Teste independente (aproximacao minha, so leitura).** Quatro blocos de 2,5 x 2,5 km com NDVI de 2024 (mosaico base) entre 0,70 e 0,85 ("veg", 58 mil pixels) e quatro blocos entre 0,35 e 0,50 ("pasto"). Para cada cena do tile (71 cenas lidas, 0 erros), mediana do NDVI dos pixels validos pelo SCL, direto das bandas red e nir (dados em `scratchpad\amostra.json`). Os blocos foram escolhidos so pelo mosaico de 2024, para nao enviesar 2025; a selecao por NDVI alto em 2024 puxa um pouco para baixo os anos seguintes (regressao a media), mas 2026 volta ao nivel de 2024, entao o vies e pequeno.
  | Ano / plataforma / baseline | n cenas | NDVI veg | red veg | nir veg | NDVI pasto |
  |---|---|---|---|---|---|
  | 2024 S2A 05.10 (jun) | 4 | 0,830 | 0,022 | 0,242 | 0,500 |
  | 2024 S2A 05.11 | 4 | 0,713 | 0,040 | 0,235 | 0,334 |
  | 2024 S2B 05.10 (jun) | 6 | 0,829 | 0,023 | 0,244 | 0,490 |
  | 2024 S2B 05.11 | 4 | 0,728 | 0,037 | 0,235 | 0,314 |
  | 2025 S2A 05.11 | 9 | 0,532 | 0,066 | 0,221 | 0,320 |
  | 2025 S2B 05.11 | 9 | 0,556 | 0,064 | 0,227 | 0,314 |
  | 2025 S2C 05.11 | 9 | 0,546 | 0,075 | 0,235 | 0,238 |
  | 2026 S2A 05.12 | 8 | 0,740 | 0,034 | 0,240 | 0,425 |
  | 2026 S2B 05.12 | 10 | 0,715 | 0,038 | 0,235 | 0,314 |
  | 2026 S2C 05.12 | 8 | 0,682 | 0,042 | 0,233 | 0,321 |
  Mediana de NDVI de vegetacao por mes (junho, julho, agosto): 2024 = 0,839 / 0,804 / 0,716; 2025 = 0,633 / 0,575 / 0,509; 2026 = 0,775 / 0,728 / 0,646. Em pasto: 2024 = 0,533 / 0,407 / 0,320; 2025 = 0,387 / 0,314 / 0,241; 2026 = 0,484 / 0,366 / 0,298.
  - **Plataforma nao explica:** em 2025, S2A, S2B e S2C dao NDVI de vegetacao quase igual (0,53 a 0,56) e todos baixos; em 2026, as tres plataformas (inclusive S2C) dao 0,68 a 0,74, como 2024. O S2C esta nos dois anos "bom" e "ruim".
  - **Baseline nao explica:** mesmo mes e mesmo baseline 05.11, agosto de 2024 = 0,716 e agosto de 2025 = 0,509. As cenas 05.10 de 2024 sao todas de junho (mes mais verde), por isso parecem "mais altas".
  - **Offset nao explica:** um erro aditivo de reflectancia (como o offset de 0,1 ou 0,0) mexeria em red e nir juntos. Em 2025 o nir da vegetacao fica igual (0,22 a 0,24, contra 0,235 a 0,244) e so o vermelho dobra (0,064 a 0,075 contra 0,022 a 0,040). Isso e o padrao de planta sob estresse (menos clorofila, mais vermelho refletido), nao de erro de calibracao. O pasto de 2025 tambem tem vermelho maior (0,13 a 0,15 contra 0,08 a 0,13).
  - Queda sazonal junho para agosto existe nos tres anos (a seca avanca); 2025 comeca ja 0,2 abaixo de 2024 em junho e se mantem 0,2 abaixo em agosto.
- **3. Fonte independente (aproximacao minha; nao e dado oficial).** Chuva diaria de reanalise ERA5 pela API de arquivo do Open-Meteo (gratuita, sem conta), ponto no centro do mosaico (cerca de -6,01; -43,52), somada por ano hidrologico (nov a abr): 2022/23 = 1.424 mm; 2023/24 = 1.049 mm; **2024/25 = 944 mm** (o menor dos quatro); 2025/26 = 1.212 mm. Abril de 2025: 86 mm, contra 235 mm (2024) e 142 mm (2026). Isto e modelo de reanalise em grade de cerca de 25 km, nao pluviometro: so indica direcao. Qualitativo, de fonte secundaria: o boletim do INPE de abril de 2025 (Infoqueima) cita chuva abaixo da media em partes do Brasil, em especial Amapa, Para e Maranhao.
  - **Queimadas nao explicam:** reportagens (noticias, nao tabela do INPE; nao conferi na fonte primaria) dizem que o Maranhao teve em jul a set de 2025 menos focos que em 2024 (jul 1.548 contra 2.320; ago 2.493 contra 2.892; set 3.857 contra 4.132). Com menos fogo e vermelho maior em area estavel, o escurecimento nao parece cicatriz de queimada.
- **Veredito:** sinal real e regional. O ano hidrologico 2024/25 foi o mais seco dos quatro na reanalise, e o NDVI de vegetacao e pasto cai em todas as cenas de 2025, em todas as plataformas e em todos os meses, com nir estavel e vermelho maior. O motivo ultimo (menos chuva, calor, outra causa) nao esta isolado; a reanalise e fraca em escala de municipio.
- **Consequencias para o produto (propostas, nao aplicadas):**
  1. A validacao 2024 x 2025 esta inflada pelo escurecimento regional: o "controle estavel" perde cerca de 0,13 a 0,25 de NDVI (vegetacao: mosaico 0,713 para 0,584, cenas 0,80 para 0,55), perto do limiar de queda 0,30. Parte da deteccao de 2025 e vegetacao seca, nao corte. A precisao contra o PRODES (77,6% dos hectares detectados caem no PRODES) ja a mede, mas declarar o fato no texto.
  2. Correcao proposta (nao aplicada): calcular, por rodada, o deslocamento mediano de NDVI de um controle estavel (pixels de vegetacao da base fora do PRODES e fora da perda candidata, por exemplo) e subtrair do NDVI final antes de aplicar "queda > 0,30", gravando o deslocamento em `limiares_usados.json`. Alternativa mais simples: ordenar o limiar por queda relativa ao controle.
  3. Em 2026 o controle volta a quase 0 (0,713 para 0,682), entao a rodada atual nao precisa da correcao e nao deve ser recalibrada; a de 2025 (validacao) precisa dela para a acuracia ser comparavel.
  4. Considerar na validacao so junho (mes menos seco), ou dar ao relatorio um aviso de "ano atipico" quando o controle se desviar mais que 0,10.
- **Limites desta analise:** amostra pequena (4 + 4 blocos, 71 cenas, mediana por cena); selecao pelo mosaico de 2024; chuva por reanalise e nao pluviometro; focos de queimada por noticia. Nao conferi em outra tile.


## T3: reproducao so pelo README, em clone limpo (2026-12-20)

Clone de https://github.com/beraymundo/inovacar-radar (commit ed33bfa), Python 3.14.4, venv novo, `pip install -e ".[dev]"` (cerca de 3 a 4 min). Passou: instalacao; `inovacar --version` (0.1.0) e `--help` de todos os 12 subcomandos; `pytest -q` 146 passed, 1 deselected em 32 s; `python -m inovacar.fontes ...` (2 min, baixou os 5 arquivos); `inovacar executar --config config/lagoa_do_mato.yaml --epoca validacao --calibrar --janela-km 5` em 3 min 20 s (18 e 23 cenas, 3 poligonos, 40,7 ha, 9 imoveis, saidas completas). Anonimizacao em `saidas/lagoa_do_mato/produto/` (mapa_anonimo.html, relatorio_anonimo.html, imoveis_prioridade_anonimizado.csv): nenhum dos 382 `cod_imovel` reais nem seu hash, nenhum padrao UF-IBGE-hash, CPF, CNPJ ou caminho local; a coluna `cod_imovel` do CSV vem como "Imovel 001". As correspondencias de "cpf" nos HTMLs sao pedacos de imagem em base64.

- **T3-1 (CORRIGIDO 2026-12-20; alta, passo faltando no README).** Em clone limpo, o comando da secao Uso falha com traceback longo de pyogrio (`dados/lagoa_do_mato/limite.gpkg: No such file`; `cli.py` linha 44, `_limites`). O README so diz que "cada pessoa os baixa ... com o codigo de `src/inovacar/fontes.py`" (secao Fontes, no fim) e nao traz o comando. O comando esta so em `docs/dados.md` linha 3: `python -m inovacar.fontes --codigo-ibge 2105922 --uf MA --bioma cerrado --saida dados/lagoa_do_mato`. Esperado: o README mostrar esse passo antes de `executar`, e a CLI dar mensagem curta ("dados ausentes, rode ...") em vez do traceback.
- **T3-2 (CORRIGIDO 2026-12-20; media, README).** Nao informa que e preciso Python 3.11+ (ou a versao exigida) nem quanto tempo/rede cada etapa leva (instalacao 3 a 4 min; download 2 min; mosaico de 5 km cerca de 3 min; municipio inteiro, horas). Um avaliador nao sabe se travou.
- **T3-3 (CORRIGIDO 2026-12-20; media, mensagem enganosa).** Com `--janela-km 5` e `--calibrar`, a saida diz `Concordancia: precisao None, revocacao None, F1 None` (`cli.py` linha 213-214, usa `rel["teste_resumo"]`, que e None quando a janela cabe num so bloco de xadrez de 5 km, sem metade de teste), embora `acuracia.json` tenha `area_toda.geral` (precisao 0,965, revocacao 0,687, F1 0,803). Alem disso, nessa janela a calibracao e a medida usam a mesma area (sem validacao fora da amostra), sem aviso. Esperado: avisar "janela menor que o bloco de teste: sem metade de validacao" e nao imprimir None.
- **T3-4 (CORRIGIDO 2026-12-20; baixa, vazamento de caminho local).** `resumo.json` grava `limiares.origem` com caminho absoluto da maquina ("calibrados nesta pasta (C:\\Users\\...)"), e a mesma linha vai ao console. Nos arquivos em `saidas/lagoa_do_mato/produto/` nao ha caminho, mas um `resumo.json` publicado de uma rodada calibrada exporia o nome de usuario. Esperado: caminho relativo a raiz do projeto.
- **T3-5 (CORRIGIDO 2026-12-20; baixa, README incoerente).** A tabela diz que `relatorio` grava `relatorio.html`; com `--anonimizar` grava `relatorio_anonimo.html` e tambem `imoveis_prioridade_anonimizado.csv` (relatorio.py linha 134-142), nenhum dos dois documentado. O mesmo vale para `mapa` (documentado) mas nao para o CSV.
- **T3-6 (CORRIGIDO 2026-12-20; baixa, observacao).** `resumo.json` da janela de 5 km diz `n_imoveis_analisados: 1544` (municipio todo) enquanto a perda so existe na janela; o numero induz a erro em testes com `--janela-km`.
- **T3-7 (CORRIGIDO 2026-12-20; baixa, anonimizacao).** O anonimato esta no codigo do imovel; os poligonos dos imoveis (geometria e area) continuam no mapa e no CSV (`area_imovel_ha`), o que permite reidentificar o imovel cruzando com o Sicar publico. Se a meta e anonimato real, declarar isso no README; hoje so se promete "sem codigo de imovel".

### BUG-13 [CORRIGIDO 2026-12-20] `perda_por_epoca_deteccao_ha` do resumo era a soma por imovel (achado pelo analista)
- Onde: `cruzamento.py`, bloco do resumo. O campo somava as colunas `ha_<epoca>` da tabela por imovel: so a parte dentro de imoveis e com dupla contagem onde imoveis se sobrepoem. Em Santa Maria de Jetiba dava 7,11 / 18,13 / 11,28 (soma 36,52 ha); o total real (`perda.gpkg`, `uniao.json`) e 9,24 / 19,76 / 15,12 (soma 44,12 ha).
- Correcao: `perda_por_epoca_deteccao_ha` agora e o total por epoca a partir de todos os poligonos de perda (dentro ou fora de imoveis). A soma por imovel continua no resumo como `soma_perda_por_imovel_por_epoca_ha`, com `nota_perda_por_epoca` explicando. O relatorio ja lia `uniao.json` e nao mudou.
- Teste: `test_uniao.py::test_perda_por_epoca_e_total_real_e_nao_soma_por_imovel` (poligono fora de imovel e dois imoveis sobrepostos).
- Conferencia (produtos regerados): Lagoa do Mato 2.253,37 / 4.290,76 (2025 e 2026) / 909,45, soma 7.453,58 = `perda_total_ha`; Santa Maria de Jetiba 9,24 / 19,76 / 15,12; ambos iguais a `uniao.json`.


## T5: pre-lancamento v1.0.0, clone limpo so pelo README (2026-12-20)

Clone de https://github.com/beraymundo/inovacar-radar (HEAD 13c9e07), Python 3.14.4, venv novo. Tempos: instalar 2 min 36 s; `pytest -q` 181 passed, 1 deselected em 28 s; baixar dados 1 min 45 s; `executar --epoca validacao --calibrar --janela-km 5` 2 min 8 s (3 poligonos, 40,7 ha, F1 0,80 da area toda, com o aviso de janela pequena); `autorizacoes --baixar-autorizacoes` 6 s; `executar --epoca atual --limiares ... --janela-km 5` 2 min 19 s (1 poligono, 16,0 ha); `unir`, `cruzar`, `base`, `autorizacoes`, `mapa`, `relatorio`, `amostrar` na epoca produto 4 a 6 s cada (56,67 ha, 12 imoveis). Anonimizacao sem `--com-autorizacoes`: nenhum dos 12 `cod_imovel`, hash, padrao UF-IBGE-hash, `nu_car_imovel`, CPF ou caminho local; nenhuma classe de autorizacao. Docker: o cliente existe (29.9.2) mas o daemon nao estava rodando (`dockerDesktopLinuxEngine` ausente); `docker build` nao foi testado.

- **[CORRIGIDO 2026-12-20] T5-1 (ALTA, vazamento de classe de autorizacao).** `mapa --anonimizar --com-autorizacoes` e `relatorio --anonimizar --com-autorizacoes` (`cli.py` linha ~289 e ~360 passam `com_autorizacoes` junto de `anonimizar`) geram `mapa_anonimo.html` com `classe_autorizacao` por poligono e legenda "Perda: sem autorizacao encontrada...", e `relatorio_anonimo.html` com a tabela de situacao e a lista por imovel. O `imoveis_prioridade_anonimizado.csv` ganha as colunas `ha_sem_autorizacao`, `ha_parcial_a_conferir`, `ha_com_autorizacoes`. Esperado: com `--anonimizar` ignorar `--com-autorizacoes` (ou recusar a combinacao com mensagem). Reproduzir: rodar `autorizacoes`, depois os dois comandos acima e `grep -ci autoriza` nos arquivos anonimos (5, 3 e 1 ocorrencias; sem a flag, 0).
- **[CORRIGIDO 2026-12-20] T5-2 (media, README).** O README nao mostra como usar `unir` numa janela: `unir` falha com "Falta .../atual/perda.tif" se so a epoca `validacao` foi rodada, e o passo de rodar `executar --epoca atual --limiares ... --janela-km 5` so aparece na secao do municipio inteiro (horas). Sugestao: um bloco "fluxo rapido completo com --janela-km 5" (validacao, atual, unir, cruzar, base, autorizacoes, mapa, relatorio).
- **[CORRIGIDO 2026-12-20] T5-3 (baixa, README).** `amostrar --epoca produto` imprime "Sem imagens (rgb ou mosaico): PNGs nao gerados." porque a pasta `produto` nao tem mosaico; o README nao diz que as imagens vem de `--com-rgb` ou da epoca com mosaico. Aviso sai, mas o usuario nao sabe o que fazer.
- **[CORRIGIDO 2026-12-20] T5-4 (baixa, saida).** Os textos com acento da CLI (`autorizacoes`: "autorizacao registrada") saem com caractere de substituicao quando a saida e um pipe no Windows (stdout em cp1252/outra codificacao). Nao afeta arquivos. Esperado: reconfigurar stdout para UTF-8 ou usar "errors=replace" consciente.
- **T5-5 (baixa, observacao).** Em Python 3.14.4 tudo passou, embora o README so garanta 3.13+; a imagem Docker usa 3.13. Sem falha.
