# Defeitos conhecidos (revisao offline do commit 47dff2c)

Revisao do testador em 2026-12-19, so com dados sinteticos. Cada defeito tem um teste `xfail(strict=True)` em `tests\test_borda_*.py`: quando o defeito for corrigido o teste passa de `xfail` para `XPASS` e a CI avisa para tirar a marca. Numeros de linha referem-se a 47dff2c. Gravidade: ALTA (numero errado no resultado entregue), MEDIA (quebra ou distorce em dado real plausivel), BAIXA (borda rara ou aviso faltando).

## Resumo

| Id | Gravidade | Onde | Efeito |
|---|---|---|---|
| BUG-06 | MEDIA | deteccao.py:71 x :108 | perda ligada so na diagonal some na vetorizacao |
| BUG-03 (CORRIGIDO 2026-12-19) | MEDIA | cruzamento.py:45 e :68 | imovel sem geometria derruba o cruzamento |
| BUG-04 (CORRIGIDO 2026-12-19) | MEDIA | cruzamento.py:45 e :68 | imovel com espinho vira GeometryCollection e derruba o cruzamento |
| BUG-02 | MEDIA | mosaico.py:149-150 | cenas de uma tile nublada podem ser cortadas por completo |
| BUG-10 | MEDIA | acuracia.py:36 | sem coluna de ano, "ano de referencia" vira todos os anos |
| BUG-09 | MEDIA | acuracia.py:93 | sem sinal na calibracao escolhe o canto da grade em silencio |
| BUG-12 | MEDIA | acuracia.py:174 | acuracia ignora queda_nbr, `detectar` aplica |
| BUG-11 | BAIXA | acuracia.py:35 e :104 | ano nulo no PRODES derruba a acuracia |
| BUG-01 | BAIXA | mosaico.py:97-99 | reflectancia > 3,2767 da a volta no int16 |
| BUG-07 | BAIXA | deteccao.py:112 | `vetorizar` com CRS em graus devolve vazio sem erro |
| BUG-08 | BAIXA | deteccao.py:139-140 | CRS do mosaico final nao e conferido |
| BUG-05 (CORRIGIDO 2026-12-19) | BAIXA | cruzamento.py:23 | prioridade "alta" por fragmento minusculo em imovel pequeno |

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

### Observacao E2-02: rodada `atual` de Lagoa do Mato detecta menos que a de validacao
- 3.510 ha (atual, 2024 x 2026) contra 5.964 ha (validacao, 2024 x 2025) com os mesmos limiares. Nao e necessariamente defeito (hipoteses: 2026 mais verde, rebrota). Sugestao: comparar NDVI medio de uma area de pasto estavel nos tres mosaicos (`mosaico_final.tif` de validacao e atual) e rodar a atual com `--limiares` mais frouxos para ver sensibilidade. Os mosaicos da validacao (3 bandas, 177 MB) e da atual (5 bandas, 323 MB) foram feitos com versoes diferentes de `mosaico.py`.
