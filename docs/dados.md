# Dados obtidos

Acessos em 2026-12-19. Código: `src\inovacar\fontes.py` (reexecutar: `python -m inovacar.fontes --codigo-ibge 2105922 --uf MA --bioma cerrado --saida dados\lagoa_do_mato`). Configuração por área em `config\*.yaml`. Todos os dados ficam em `dados\<município>\` (9,2 MB no total; a pasta não vai para o Git). Sistema de coordenadas dos vetores: SIRGAS 2000 (EPSG:4674); da cobertura: WGS 84 (EPSG:4326), 10 m (cerca de 0,0000833 grau).

Legenda: **oficial** = número devolvido pela fonte; **cálculo meu** = derivado por mim dos dados oficiais.

## Resumo dos números conferidos

| Item | Lagoa do Mato (MA, 2105922) | Santa Maria de Jetibá (ES, 3204559) |
|---|---|---|
| Área do limite (cálculo meu, na projeção métrica) | 151.274 ha (EPSG:31983) | 73.527 ha (EPSG:31984) |
| Imóveis do CAR (oficial, WFS) | 1.544 | 5.113 |
| Soma da coluna `area` dos imóveis (oficial) | 168.748 ha | 66.212 ha |
| Feições PRODES 2020-2025 que tocam o retângulo | 1.951 (2026: mais 275) | 582 |
| **PRODES 2025 dentro do limite** (cálculo meu) | **6.046,6 ha** (178 feições dentro, de 282 no retângulo) | **41,6 ha** (24 de 45) |
| PRODES 2024 dentro do limite | 2.631,3 ha | 44,9 ha |
| WorldCover 2021 classe 10 (árvores) no retângulo | 74,8% | 67,8% |
| Vegetação nativa (classes 10, 20, 90, 95) no retângulo | 80,5% | 67,8% |

Série PRODES dentro do limite (ha, cálculo meu): MA 2020 1.083; 2021 1.480; 2022 2.043; 2023 2.080; 2024 2.631; 2025 6.047; 2026 2.264 (ver nota). ES 2020 122; 2021 119; 2022 98; 2023 112; 2024 45; 2025 42.

Observações sobre os números:

- A soma das áreas dos imóveis de Lagoa do Mato (168.748 ha) passa da área do município (151.274 ha). O CAR é autodeclarado: há sobreposição entre imóveis e imóveis que invadem o município vizinho (o filtro é pelo código do município declarado). Não é erro de download. Qualquer conta por imóvel precisa tratar sobreposição.
- O PRODES vem em polígonos de cena inteira que cruzam o retângulo, por isso há mais feições no retângulo do que dentro do limite. Os hectares acima já são recortados pelo limite (geometrias corrigidas com `make_valid`).
- O PRODES 2025 de Lagoa do Mato (6.047 ha) é mais que o dobro de 2024. Foi o que o WFS devolveu; não verifiquei a causa (pode ser um polígono grande). Conferir os maiores polígonos antes de usar como verdade absoluta.
- O WFS do PRODES Cerrado já traz a classe `d2026` (imagens de 2026-08-12 em Lagoa do Mato). Parece dado preliminar do ciclo seguinte; não usar como referência final. No ES a série termina em 2025.
- Os percentuais de WorldCover são do retângulo que envolve o município, não só do município.

## Fontes

### 1. Limite municipal (IBGE) - oficial

- URL: `https://servicodados.ibge.gov.br/api/v3/malhas/municipios/{codigo}?formato=application/vnd.geo+json&qualidade=maxima` e nome em `.../api/v1/localidades/municipios/{codigo}`.
- Camada: malha municipal (GeoJSON), salva como `limite.gpkg`. 1 feição por município; 0,1 MB cada.
- Código de Santa Maria de Jetibá confirmado na API: **3204559** (ES). Lagoa do Mato: 2105922 (MA).
- Licença: não encontrei texto de licença na resposta da API. Dados públicos do IBGE; tratar como dado aberto com citação da fonte. Termos exatos: pendente de conferir no site do IBGE.

### 2. Imóveis do CAR (Sicar) - oficial

- URL: `https://geoserver.car.gov.br/geoserver/sicar/wfs`, camadas `sicar:sicar_imoveis_ma` e `sicar:sicar_imoveis_es`, filtro `cod_municipio_ibge=<código>`, ordenação por `cod_imovel`, páginas de 2.000.
- Colunas disponíveis na camada: cod_imovel, status_imovel, dat_criacao, data_atualizacao, area, condicao, uf, municipio, cod_municipio_ibge, m_fiscal, tipo_imovel, geometria. **Não há coluna de nome nem de CPF.** O código mantém só: cod_imovel, area (ha), condicao, status_imovel, tipo_imovel, m_fiscal, geometria. Teste garante que colunas pessoais seriam descartadas.
- Feições: MA 1.544; ES 5.113. Tamanho: 0,74 MB e 3,09 MB. Todos com `cod_imovel` único. Situação (campo `status_imovel`): AT ativo, PE pendente, CA cancelado (MA: 1.499 / 3 / 42; ES: 5.024 / 49 / 40).
- Total da camada `sicar_imoveis_ma` no estado: 420.908 feições (oficial, no momento do acesso).
- Problema técnico: o servidor só aceita TLS 1.2 com cifras antigas (RSA); o Python moderno falha no aperto de mão. A função `sessao_http()` baixa o nível de segurança de cifras (`SECLEVEL=1`) só para este host; o certificado continua verificado.
- Licença/termos: o GetCapabilities não declara licença. Dado público do Sicar; termos de uso: pendente de conferir.

### 3. PRODES (INPE / TerraBrasilis) - oficial

- URL: `https://terrabrasilis.dpi.inpe.br/geoserver/{workspace}/ows`, workspaces `prodes-cerrado-nb` (MA) e `prodes-mata-atlantica-nb` (ES), camada `yearly_deforestation`, filtro `BBOX(geom, ..., 'EPSG:4326')` com o retângulo do município e `year>=2020`.
- Observação: o `BBOX` precisa do CRS explícito no texto do filtro; sem ele o servidor devolve zero feições.
- Colunas mantidas: year, class_name (ex.: d2025), main_class (só DESMATAMENTO), area_km, image_date, state, geometria. Ano de cada polígono em `year`.
- Feições salvas: MA 2.226 (2020-2026); ES 582 (2020-2025). Tamanho: 0,1 MB cada.
- Licença: não declarada no GetCapabilities. O TerraBrasilis publica como dado aberto; texto da licença (creio ser Creative Commons, não confirmado): pendente de conferir.

### 4. Cobertura / vegetação nativa - ESA WorldCover (aproximação) e MapBiomas (pendência)

**MapBiomas: não foi possível obter sem conta. Registrado como pendência.**

- O endereço público documentado pelo MapBiomas para as coleções antigas (`https://storage.googleapis.com/mapbiomas-public/initiatives/brasil/collection_8/lclu/coverage/brasil_coverage_2022.tif`) devolve HTTP 403 "Anonymous caller does not have storage.objects.get access". O mesmo para coleções 9, 10, 10.1 e 11, nas grafias `lclu`/`lulc` e `brasil`/`brazil`. A listagem do bucket também é negada. Ou seja, o acesso anônimo foi fechado (ou os caminhos mudaram e não estão publicados).
- O portal de dados `https://data.mapbiomas.org` (Dataverse, licença CC BY 4.0) lista a Coleção 10 (1985-2024, doi:10.58053/MapBiomas/5P83DF), mas o registro não tem arquivos: só estatísticas. Coleção 11 (1985-2025, lançada em agosto de 2026) tem documentação em `brasil.mapbiomas.org`, sem link direto anônimo achado.
- Caminhos que exigem conta ou ação do usuário: plataforma `plataforma.brasil.mapbiomas.org` (botão Download, exige login) e Google Earth Engine (exige conta). **Pendência para o usuário**: se quiser a base MapBiomas, baixar o GeoTIFF do município da Coleção 11, ano 2025, e salvar em `dados\<município>\mapbiomas.tif`. `baixar_mapbiomas()` existe e tenta o endereço anônimo, falhando com mensagem clara se continuar fechado.

**Alternativa aberta usada: ESA WorldCover 10 m, versão 2.0.0, ano 2021.**

- URL: `https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{bloco}_Map.tif` (COG público na AWS, sem conta). Blocos de 3 x 3 graus; o código lê só a janela do município (2 blocos em MA, 1 em ES) e grava `cobertura.tif` (1,3 MB e 1,0 MB, compressão deflate).
- Licença: CC BY 4.0 (declarada pela ESA para o WorldCover; citar "ESA WorldCover 2021 v200 / Zanaga et al."). Não verifiquei de novo o texto neste acesso.
- Classes usadas como vegetação nativa: 10 árvores, 20 arbustos, 90 áreas úmidas herbáceas, 95 mangue. **A classe 30 (campo) ficou de fora**, porque mistura pasto e campo nativo (16% do retângulo em MA, 31% em ES, sobretudo pasto no ES). Efeito: campos nativos do Cerrado não entram na detecção; o radar fica conservador.
- Limitações: (a) é 2021, três anos antes do primeiro mosaico (2024); pixels desmatados entre 2021 e 2024 contam como vegetação na base, mas não produzem queda de NDVI entre 2024 e 2025, então não geram falso alarme por si; (b) a legenda do WorldCover não separa savana de floresta; (c) a exatidão publicada pelo WorldCover é global (cerca de 75% de acurácia geral), não medida por mim nestas áreas; (d) é produto da ESA, não o do desafio/Brasil, o que deve ser dito na apresentação.
- Alternativa adicional possível, não implementada: máscara derivada do PRODES acumulado; não disponível por WFS recortado de forma simples.

## Pendências

1. MapBiomas Coleção 11 (2025): precisa de ação do usuário (login na plataforma). Sem isso, base = WorldCover 2021.
2. Termos/licença de IBGE, Sicar e PRODES: não declarados nas respostas técnicas; conferir nos sites antes de publicar dados derivados. Os dados brutos não são versionados no Git.
3. Investigar o pico de 6.047 ha do PRODES 2025 em Lagoa do Mato (poucos polígonos grandes?).
