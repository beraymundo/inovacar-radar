# Dados obtidos

> Este documento cita arquivos de trabalho que não são publicados (como `numeros.md`, `plano.md`, `formulario.md`, `respostas_formulario.md`, `backlog.md`, `log.md` e a pasta `saidas`).

Acessos em 2026-12-19. Código: `src\inovacar\fontes.py` (reexecutar: `python -m inovacar.fontes --codigo-ibge 2105922 --uf MA --bioma cerrado --saida dados\lagoa_do_mato`). Configuração por área em `config\*.yaml`. Todos os dados ficam em `dados\<município>\` (cerca de 10 MB no total; a pasta não vai para o Git). Sistema de coordenadas dos vetores: SIRGAS 2000 (EPSG:4674); da cobertura: WGS 84 (EPSG:4326), 10 m (cerca de 0,0000833 grau).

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
- O PRODES 2025 de Lagoa do Mato (6.047 ha) é mais que o dobro de 2024. Investigado em 2026-12-19: ver a seção "Consistência do PRODES 2025 em Lagoa do Mato" abaixo. Conclusão: dado consistente com o DETER, usável como referência de acurácia, com as ressalvas listadas lá.
- O WFS do PRODES Cerrado já traz a classe `d2026` (imagens de 2026-08-12 em Lagoa do Mato). Parece dado preliminar do ciclo seguinte; não usar como referência final. No ES a série termina em 2025.
- Os percentuais de WorldCover são do retângulo que envolve o município, não só do município.

## Fontes

### 1. Limite municipal (IBGE) - oficial

- URL: `https://servicodados.ibge.gov.br/api/v3/malhas/municipios/{codigo}?formato=application/vnd.geo+json&qualidade=maxima` e nome em `.../api/v1/localidades/municipios/{codigo}`.
- Camada: malha municipal (GeoJSON), salva como `limite.gpkg`. 1 feição por município; 0,1 MB cada.
- Código de Santa Maria de Jetibá confirmado na API: **3204559** (ES). Lagoa do Mato: 2105922 (MA).
- Licença/termos (conferido em 2026-12-19): **não encontrei uma licença aberta explícita (como CC BY) para as malhas**. O que existe é o "Leia-me" da malha municipal (`https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2022/Leia_me.pdf`, baixado e lido), com "considerações sobre as limitações de uso e isenção de responsabilidade": o IBGE não define limites territoriais legais e não se responsabiliza pelo uso para finalidade diferente da compilação de dados estatísticos. A página institucional de termos de uso (`ibge.gov.br/acesso-informacao/institucional/termos-de-uso.html`) devolveu HTTP 403 ao meu acesso automático, então não li o texto. Enquadramento geral: dado público produzido por órgão federal (Lei de Acesso à Informação, Lei 12.527/2011) e Política de Dados Abertos federal, cuja norma (Resolução CGINDA 3/2017) pede citação da fonte e respeito aos termos do conjunto. Uso recomendado: citar "IBGE, Malha Municipal (API de malhas v3)" e dizer que o limite é de referência estatística, não demarcação legal. **Pendência humana**: ler os termos na página do IBGE em navegador, se o projeto for publicar o limite como dado redistribuído.

### 2. Imóveis do CAR (Sicar) - oficial

- URL: `https://geoserver.car.gov.br/geoserver/sicar/wfs`, camadas `sicar:sicar_imoveis_ma` e `sicar:sicar_imoveis_es`, filtro `cod_municipio_ibge=<código>`, ordenação por `cod_imovel`, páginas de 2.000.
- Colunas disponíveis na camada: cod_imovel, status_imovel, dat_criacao, data_atualizacao, area, condicao, uf, municipio, cod_municipio_ibge, m_fiscal, tipo_imovel, geometria. **Não há coluna de nome nem de CPF.** O código mantém só: cod_imovel, area (ha), condicao, status_imovel, tipo_imovel, m_fiscal, geometria. Teste garante que colunas pessoais seriam descartadas.
- Feições: MA 1.544; ES 5.113. Tamanho: 0,74 MB e 3,09 MB. Todos com `cod_imovel` único. Situação (campo `status_imovel`): AT ativo, PE pendente, CA cancelado (MA: 1.499 / 3 / 42; ES: 5.024 / 49 / 40).
- Total da camada `sicar_imoveis_ma` no estado: 420.908 feições (oficial, no momento do acesso).
- Problema técnico: o servidor só aceita TLS 1.2 com cifras antigas (RSA); o Python moderno falha no aperto de mão. A função `sessao_http()` baixa o nível de segurança de cifras (`SECLEVEL=1`) só para este host; o certificado continua verificado.
- Licença/termos (conferido em 2026-12-19): **não encontrei licença nem termos de uso publicados para o WFS `geoserver.car.gov.br`**. O GetCapabilities não declara licença; a página do catálogo Conecta gov.br da API `sicar-imovel` (`https://www.gov.br/conecta/catalogo/apis/sicar-imovel`) não menciona licença nem "dados abertos" e trata de outra API (acesso controlado a órgãos públicos), diferente do WFS público; a consulta pública `https://consultapublica.car.gov.br/publico/` não trouxe texto acessível ao meu acesso automático. O WFS está aberto sem autenticação, e a camada traz só geometria e atributos do imóvel (sem nome nem CPF). Tratar como dado público sem licença declarada: citar "SFB/MGI, Sicar, consulta pública" e tratar o resultado por imóvel como indicativo, não como ato oficial. **Pendência humana/jurídica**: confirmar com o SFB/MGI (ou com a Enap, que organiza o desafio) se a redistribuição de listas por imóvel é permitida; neste projeto os dados brutos não vão para o Git e o mapa de demonstração não deve expor `cod_imovel` de quem não for da área de teste sem essa confirmação.

### 3. PRODES (INPE / TerraBrasilis) - oficial

- URL: `https://terrabrasilis.dpi.inpe.br/geoserver/{workspace}/ows`, workspaces `prodes-cerrado-nb` (MA) e `prodes-mata-atlantica-nb` (ES), camada `yearly_deforestation`, filtro `BBOX(geom, ..., 'EPSG:4326')` com o retângulo do município e `year>=2020`.
- Observação: o `BBOX` precisa do CRS explícito no texto do filtro; sem ele o servidor devolve zero feições.
- Colunas mantidas: year, class_name (ex.: d2025), main_class (só DESMATAMENTO), area_km, image_date, state, geometria. Ano de cada polígono em `year`.
- Feições salvas: MA 2.226 (2020-2026); ES 582 (2020-2025). Tamanho: 0,1 MB cada.
- Licença (conferida em 2026-12-19): página oficial "Citações e Licença de Uso" do TerraBrasilis, `https://www.terrabrasilis.dpi.inpe.br/?p=1216` (lida): o programa de monitoramento dos biomas brasileiros do INPE é licenciado em **Creative Commons Atribuição-CompartilhaIgual 4.0 Internacional (CC BY-SA 4.0)**, texto em `http://creativecommons.org/licenses/by-sa/4.0/`. Citação indicada para a plataforma: Assis, L. F. F. G. et al., "TerraBrasilis: A Spatial Data Analytics Infrastructure for Large-Scale Thematic Mapping", ISPRS Int. J. Geo-Inf. 8(11):513, 2019, doi:10.3390/ijgi8110513. Vale para PRODES e DETER (mesma plataforma; não achei lista de licença por camada). Efeito prático do CompartilhaIgual: produtos derivados que redistribuam dados PRODES/DETER devem sair em CC BY-SA 4.0 (o código do repositório continua Apache 2.0; os dados derivados é que seguem a licença da fonte).

### 4. Cobertura / vegetação nativa - MapBiomas (espelho aberto) e ESA WorldCover

#### 4a. MapBiomas Brasil Coleção 10, 2024 (obtido em 2026-12-19, sem conta)

- **Caminho achado:** espelho público no Source Cooperative (Radiant Earth), mantido por terceiros (WRI, repositório `github.com/wri/rural-land`), **não é o canal oficial do MapBiomas**. Página: `https://source.coop/tristangruppwri/mapbiomas`; catálogo STAC: `https://data.source.coop/tristangruppwri/mapbiomas/catalog.json`; arquivo: `https://data.source.coop/tristangruppwri/mapbiomas/mapbiomas-brazil/mapbiomas_brazil_{ano}/mapbiomas_brazil_{ano}.tif`, anos 2019 a 2024. COG de 30 m em EPSG:4326, uint8, nodata 0, 154.470 x 146.483 pixels (Brasil inteiro), com leitura por janela (HTTP range, sem baixar o arquivo inteiro).
- **Conferido:** o `collection.json` declara "2019-2024 is Collection 10", pixels com o código nacional bruto, e cada arquivo traz as tags `CLASS_<código>` e `MAPBIOMAS_COLLECTION = MapBiomas Brazil Collection 10`. A legenda de origem citada nas tags é `https://brasil.mapbiomas.org/wp-content/uploads/sites/4/2025/08/Legenda-Colecao-10-Legend-Code.pdf`. Li a janela de Lagoa do Mato e de Santa Maria de Jetibá e as classes batem com o esperado (Cerrado: formação florestal e savânica; ES: floresta, mosaico de usos, café).
- **Limitações:** (a) é uma cópia de terceiros, sem garantia de que seja idêntica ao arquivo oficial (não comparei byte a byte com a plataforma); (b) só vai até 2024 (a Coleção 11, 1985-2025, não está nesse espelho); (c) o próprio catálogo avisa que alguns rasters declarados podem não estar no bucket (2024 está); (d) 2024 é o ano certo para o "antes" de 2024, mas **o PRODES 2025 e o mosaico 2025 vêm depois**.
- **Licença:** o espelho declara **CC-BY-SA-4.0**, atribuição "MapBiomas Project (mapbiomas.org)". O catálogo do Google Earth Engine lista o asset oficial do MapBiomas como CC-BY-4.0 (informação de busca; não abri essa página). As duas divergem; usar a mais restritiva (CC BY-SA 4.0) para o que redistribuirmos. Citar: "MapBiomas Project - Collection 10 of the Annual Land Use Land Cover Maps of Brazil".
- **Saídas:** `dados\lagoa_do_mato\mapbiomas.tif` (0,26 MB, 2.034 x 1.603 px) e `dados\santa_maria_de_jetiba\mapbiomas.tif` (0,31 MB, 1.098 x 1.674 px), recorte do retângulo do município com margem de 0,005 grau, deflate. Tags de legenda preservadas.
- **Função:** `inovacar.fontes.baixar_mapbiomas(bbox, saida, ano=2024, url=None)`; `baixar_area()` chama e, se falhar, só avisa (a base WorldCover continua). Teste offline com COG local em `tests\test_fontes.py`.

Classes nativas da legenda (Coleção 10, códigos nacionais). Constante `CLASSES_NATIVAS_MAPBIOMAS` e chave `mapbiomas:` nos YAMLs (a chave `cobertura:` do WorldCover foi mantida):

| Código | Classe | Entra como nativa? |
|---|---|---|
| 3 | Formação florestal | sim |
| 4 | Formação savânica | sim |
| 5 | Mangue | sim |
| 6 | Floresta alagável | sim |
| 11 | Campo alagado e área pantanosa | sim |
| 12 | Formação campestre | sim |
| 49 | Restinga arbórea | sim |
| 50 | Restinga herbácea | sim |
| 1, 10 (agregados "Floresta" e "Vegetação herbácea e arbustiva") | níveis superiores da legenda | não apareceram nos recortes; se aparecerem em outro ano, tratar como nativa |
| 9 Silvicultura; 14/15 Agropecuária/Pastagem; 18/19/20/36/39/40/41/46/47/48/62 lavouras; 21 Mosaico de usos; 22-25, 29-33 não vegetado/água/mineração/urbano; 27 não observado; 35, 75 | | não |

A decisão "campo nativo conta (12), pastagem não (15)" é minha, pela legenda; o 12 mistura campo nativo do Cerrado e pode ter erro de fronteira com pasto.

Números (cálculo meu, no retângulo do município): **Lagoa do Mato** 78,1% nativa pela lista acima (WorldCover: 80,5%); **Santa Maria de Jetibá** 42,8% (WorldCover: 67,8%). A grande diferença no ES vem de 32,8% de "Mosaico de usos" (classe 21) no MapBiomas, que o WorldCover enxerga como árvores/lavoura. Dos pixels do PRODES 2025 (rasterizados sem recortar pelo limite), **96,6% em Lagoa do Mato e 65,4% em Santa Maria de Jetibá já eram nativos no MapBiomas 2024**; no ES 30,3% caem em "mosaico de usos". Leitura: em Lagoa do Mato o MapBiomas acompanha bem o desmatamento do PRODES; no ES o desmatamento do PRODES é pequeno (42 ha) e em parte cai em mosaico, então a base MapBiomas deixaria o ES mais conservador, e o WorldCover mais permissivo.

**Como tentei antes (todos sem conta, sem captcha, sem aceitar termos):** bucket oficial `storage.googleapis.com/mapbiomas-public` (coleções 8 a 11, grafias `lclu`/`lulc`, `brasil`/`brazil`): HTTP 403 e listagem negada; portal de dados `data.mapbiomas.org` (Dataverse, Coleção 10, doi 10.58053/MapBiomas/5P83DF): registro sem arquivos; páginas de download em `brasil.mapbiomas.org` (`/en/colecoes-mapbiomas`, `/en/?p=986`): HTTP 404 ao meu acesso; Zenodo: só derivados (por exemplo percentuais de uso por município 1985-2024 em CSV/Parquet, CC BY 4.0, `zenodo.org/records/19285752`), sem raster completo; Source Cooperative: **funcionou**. Não achei serviço WMS/WCS aberto do MapBiomas. Plataforma `plataforma.brasil.mapbiomas.org` e Earth Engine exigem login: não usados.

#### 4b. ESA WorldCover 10 m, versão 2.0.0, ano 2021 (base original, mantida)

- URL: `https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{bloco}_Map.tif` (COG público na AWS, sem conta). Blocos de 3 x 3 graus; o código lê só a janela do município (2 blocos em MA, 1 em ES) e grava `cobertura.tif` (1,3 MB e 1,0 MB, deflate).
- Licença (conferida em 2026-12-19 na página oficial de download `https://worldcover2021.esa.int/download`, via busca; e no catálogo do Earth Engine): produto "gratuito, sem restrição de uso", **CC BY 4.0**. Atribuição sugerida: "(c) ESA WorldCover project / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium"; citar Zanaga, D. et al., "ESA WorldCover 10 m 2021 v200", doi:10.5281/zenodo.7254221.
- Classes usadas como vegetação nativa: 10 árvores, 20 arbustos, 90 áreas úmidas herbáceas, 95 mangue. A classe 30 (campo) ficou de fora, porque mistura pasto e campo nativo (16% do retângulo em MA, 31% em ES).
- Limitações: (a) é 2021; (b) a legenda não separa savana de floresta; (c) a exatidão publicada é global (cerca de 75%), não medida por mim nestas áreas; (d) é produto da ESA, não do Brasil.
- Com o MapBiomas disponível, a recomendação é **usar MapBiomas 2024 como base principal** (data mais próxima, legenda brasileira, 30 m) e WorldCover como comparação/sensibilidade. Quem trocar a base no código deve ler `mapbiomas.classes_nativas` em vez de `cobertura.classes_nativas`.

### 5. DETER (INPE / TerraBrasilis) - oficial, usado só como conferência

- URL: `https://terrabrasilis.dpi.inpe.br/geoserver/deter-cerrado-nb/ows`, camada `deter-cerrado-nb:deter_cerrado` (WFS 2.0.0). A coluna de geometria se chama `st_multi` (no filtro: `BBOX(st_multi,x0,y0,x1,y1,'EPSG:4326') AND view_date>='2024-08-01'`). Colunas: classname, view_date, sensor, satellite, areatotalkm, uc, municipality, uf, publish_month etc.
- Salvo em `dados\lagoa_do_mato\deter.gpkg` (feições recortadas pelo limite, com `classname`, `view_date`, `ha`). 410 feições no retângulo desde 2024-08-01, 296 dentro do município; todas da classe `DESMATAMENTO_CR` (corte raso).
- Licença: a mesma da plataforma TerraBrasilis, CC BY-SA 4.0 (ver seção 3). O DETER é um sistema de alerta, não oficial para a taxa de desmatamento (a taxa oficial é do PRODES).
- O download fica em `scripts/preparar_ponte.py`. Para a Amazônia, o serviço é `https://terrabrasilis.dpi.inpe.br/geoserver/deter-amz/ows`, camada `deter-amz:deter_amz`, coluna de geometria `geom` (conferido em 26/12/2026, com dois municípios: um com alertas e um sem).

### 6. Sentinel-2 L2A via Earth Search (AWS / Element 84)

- URL: `https://earth-search.aws.element84.com/v1`, coleção `sentinel-2-l2a`. Registro: `https://registry.opendata.aws/sentinel-2-l2a-cogs/`; README: `https://github.com/Element84/earth-search`.
- Licença (conferida em 2026-12-19 no JSON da coleção): campo `license` = "proprietary" (rótulo genérico do STAC) com o link `https://sentinel.esa.int/documents/247904/690755/Sentinel_Data_Legal_Notice`, o aviso legal do Copernicus Sentinel. O registro da AWS descreve o acesso aos dados Sentinel como "free, full and open". Não li o PDF do aviso legal; pela prática do Copernicus, a atribuição esperada é "Contains modified Copernicus Sentinel data [ano]" (a confirmar no PDF). Citar também o Earth Search como fonte do acesso.
- Não baixei cenas neste passo.

### 7. Autorizações de supressão (Sinaflor / Ibama) - cruzamento opcional, adicionado em 2026-12-20

- URL: `https://pamgia.ibama.gov.br/server/services/SINAFLORGEO/sinaflor_proj_externo_merge_a/MapServer/WFSServer`, camada `sinaflor_proj_externo_merge_a` (WFS 2.0.0, saída `GEOJSON`; `application/json` não é aceito, `sortBy` também não). Filtro por caixa na ordem latitude, longitude (`bbox=sul,oeste,norte,leste,EPSG:4674`); a saída GeoJSON declara EPSG:4326, tratada como SIRGAS 2000 (diferença desprezível). Função: `fontes.baixar_autorizacoes`; contagem esperada por `resultType=hits`, conferida contra a baixada e gravada em `autorizacoes.gpkg.json` (campos `n_esperado_servidor`, `n_baixado`, `completo`).
- Consulta de 2026-12-20: Lagoa do Mato (caixa do município) 48 polígonos esperados e 48 baixados, em 2,2 s; Santa Maria de Jetibá 746 esperados e 746 baixados, em 3,6 s. Salvo em `dados\lagoa_do_mato\autorizacoes.gpkg` e `dados\santa_maria_de_jetiba\autorizacoes.gpkg`.
- Colunas mantidas: tipo, órgão, município, UF, datas (início e fim de validade, atualização), status, `nu_autorizacao`, `nu_car_imovel` (uso interno; nunca em saída anonimizada), área e geometria. Descartadas na leitura: nome do detentor, CPF/CNPJ (mesmo mascarados), nome do empreendimento e demais campos.
- Só autorizações de uso alternativo do solo e supressão contam; manejo é ignorado, e canceladas ou suspensas também.
- **Licença: não encontrada.** O painel do Ibama não traz termo de uso na página consultada; tratar como dado público de acesso aberto sem licença explícita, citando a fonte e a data da consulta. Pendência: confirmar com o Ibama.
- Limites: o serviço é lento e pode vir incompleto (por isso a conferência de contagem e as rodadas de repetição); cobertura desigual entre estados; atraso de registro; ver `docs\evolucao_autorizacoes.md`.

## Consistência do PRODES 2025 em Lagoa do Mato (conferido em 2026-12-19)

Pergunta: o pico de 6.047 ha (contra 2.631 ha em 2024) é real ou artefato? Números abaixo são cálculos meus sobre dados oficiais do WFS, recortados pelo limite municipal.

- **Todos os 178 polígonos de 2025 trazem a mesma `image_date` 2025-08-28** (o de 2024: 2024-08-11; o de 2026: 2026-08-12). Ou seja, é a data de referência do ciclo, não a data de cada evento. Classe `d2025`, só `DESMATAMENTO`.
- **Concentração:** os dois maiores polígonos têm 1.355 ha e 1.202 ha, juntos 42% do total; o terceiro tem 512 ha dentro do município (547 ha no total), e os dez maiores somam 73,5%. Mediana: 4,3 ha; média 34 ha. Em 2024 o maior era 388 ha dentro do município (833 ha no total). Os polígonos grandes são muito irregulares (índice de compacidade 0,02 a 0,04), o que combina com grandes frentes de abertura, e não com um erro de geometria de cena.
- **Comparação com o DETER do mesmo ciclo** (alertas com `view_date` de 2024-08-01 a 2025-07-31, corte raso, recortados pelo limite): **5.325 ha em 167 feições**, contra 6.047 ha do PRODES. Sobreposição espacial: 4.575 ha, ou seja 86% da área DETER cai dentro do PRODES 2025 e 76% do PRODES 2025 foi alertado pelo DETER. Cada um dos dois maiores polígonos do PRODES é coberto pelo DETER em 85% (1.153 de 1.355 ha) e 88% (1.057 de 1.202 ha). O PRODES é maior que o DETER, o esperado (o DETER perde áreas sob nuvem e áreas pequenas). Os maiores alertas DETER do ciclo foram em março a junho de 2025 (por exemplo 303 ha em 2025-03-14).
- **Sobreposição com anos anteriores:** só 2 ha do PRODES 2025 coincidem com polígonos de 2020 a 2024, ou seja, não é a mesma área reentrando na série.
- **MapBiomas 2024:** 96,6% dos pixels do PRODES 2025 eram vegetação nativa no mapa de 2024, coerente com desmatamento novo sobre vegetação.
- **Painel TerraBrasilis:** o painel interativo exige navegador (JavaScript); não o li. A comparação foi feita direto no WFS oficial que o alimenta, não no painel. Número do painel por município: não conferido.
- **Avaliação:** o aumento é real e consistente com o DETER, com a localização em polígonos grandes e com o MapBiomas: **dado adequado como referência de acurácia**. Ressalvas: (1) o PRODES é anual e mapeia só cortes rasos acima de cerca de 1 ha (desmatamento detectável em Landsat 30 m); (2) por ter só a data de referência do ciclo, não dá para saber o mês do evento, então o radar com mosaicos de jun-ago/2024 e jun-ago/2025 mede bem a maior parte, mas um corte feito entre jun e ago/2024 (antes da janela do ciclo) ou entre ago e ago/2025 após o mosaico escapa; (3) com dois polígonos de 42% da área, a precisão e a revocação por área ficarão muito sensíveis a acertar ou errar essas duas frentes; reportar também o resultado sem elas e por classes de tamanho; (4) a metade de teste vai concentrar ou não esses polígonos, o que precisa ser conferido ao dividir a área; (5) o ES tem só 42 ha de PRODES 2025 em 24 feições, então a validação ali é fraca estatisticamente (usar só para alarme falso).

## Pendências

1. MapBiomas: resolvido por espelho de terceiros (2024, Coleção 10). Se o usuário quiser a Coleção 11 (2025) oficial, baixar pela plataforma (login) e salvar como `mapbiomas.tif`; comparar com o espelho em amostra para ver se há diferença.
2. Termos de uso do IBGE (texto da página institucional não lido, HTTP 403) e do Sicar (nenhum texto achado): conferir por pessoa antes de redistribuir dados derivados por imóvel.
3. Licença CC BY-SA 4.0 (PRODES/DETER e espelho MapBiomas) obriga compartilhar dados derivados nas mesmas condições: decidir ao publicar mapas e GeoPackages.
4. Painel do TerraBrasilis (número por município) não conferido; aceitável, pois o WFS é a mesma base.
5. Incluir download do DETER em `fontes.py` se for usado no pipeline.

### PRODES 2026 preliminar (nova cópia, 2026-12-20)

- URL: `https://terrabrasilis.dpi.inpe.br/geoserver/prodes-cerrado-nb/ows`, camada `yearly_deforestation` (mesmo WFS da seção 3), retângulo de Lagoa do Mato, `year>=2020`, via `inovacar.fontes.baixar_prodes`. Acesso em 2026-12-20, sem conta.
- Arquivo: `dados\prodes2026\prodes_cerrado_2020_2026.gpkg`, 2,7 MB, 2.226 feições (2020 a 2026; 2026 = 275, `image_date` 2026-08-12). Licença: CC BY-SA 4.0 (seção 3).
- Conferido: as 282 feições de 2025 coincidem em número e área (7.672,4 ha) com a cópia de 19/12 (`dados\lagoa_do_mato\prodes.gpkg`, não alterada). Dentro do município: 2025 = 6.048,8 ha; 2026 = 2.264,1 ha. **Preliminar**: não usar como referência final nem como taxa oficial.

### PRODES Mata Atlântica, tentativa de 2026 (2026-12-20)

- URL: `https://terrabrasilis.dpi.inpe.br/geoserver/prodes-mata-atlantica-nb/ows`, camada `yearly_deforestation`, retângulo de Santa Maria de Jetibá (-41,0363 a -40,5953; -20,2274 a -19,9416), `year>=2020`, via `inovacar.fontes.baixar_prodes` (script `saidas\exp_prodes2026\baixar_smj.py`). Acesso em 2026-12-20, sem conta.
- Arquivo: `dados\prodes2026_ma\prodes_ma_2020_2026.gpkg`, 582 feições (2020: 114, 2021: 138, 2022: 96, 2023: 132, 2024: 57, 2025: 45). **Não existe 2026**: o ano máximo da camada inteira é 2025. Licença: a mesma do TerraBrasilis (seção 3). A cópia anterior (`dados\santa_maria_de_jetiba\prodes.gpkg`) não foi alterada.



#### 4a-2. MapBiomas 2022 e 2023 (régua de ganho, tarefa B1, obtido em 2026-12-20, sem conta)

- Mesma fonte, URL e licença da 4a (espelho Source Cooperative, CC BY-SA 4.0 declarada, atribuição "MapBiomas Project - Collection 10 of the Annual Land Use Land Cover Maps of Brazil"; espelho não oficial). Anos 2023 e 2022.
- Saídas: `dados\lagoa_do_mato\mapbiomas_2023.tif` (0,25 MB) e `mapbiomas_2022.tif` (0,24 MB), recortadas com `inovacar.fontes.baixar_mapbiomas` (margem 0) nos limites exatos do `mapbiomas.tif` de 2024; conferido: mesma grade (2.034 x 1.603 px, mesmo transform).
- Derivado: `dados\lagoa_do_mato\ref_ganho_2023_2024.gpkg` (ganho de vegetação nativa; números e ressalvas em `docs\numeros.md` seção 14, experimental). Por ser derivado do espelho, herda CC BY-SA 4.0.

## Bases de referência (acesso em 2026-12-23, sem conta)

| Fonte | URL | Camada / arquivo | Licença ou termos | Tamanho | Conferido |
|---|---|---|---|---|---|
| FBDS, uso do solo municipal | `https://geo.fbds.org.br/<UF>/<MUNICIPIO>/USO/` | `dados\fbds\*_USO.shp` (baixados antes desta data) | "Restrições Legais: Irrestrito" (PDF de metadados) | - | classes, áreas, ano da imagem |
| FBDS, documentação | `https://geo.fbds.org.br/` | `dados\fbds\doc\` (PDF, mapas JPG, tabela) | idem | 23 MB | RapidEye 2013 nos mapas JPG; a tabela XLS não foi lida |
| IJSN, uso do solo ES 2019-2020 (Geobases) | `https://ide.geobases.es.gov.br/geoserver/ows` | `geonode:ijsn_map_uso_solo_es_2019_20200`, `cod_ibge=3204559`, `dados\ijsn\` | "Public Domain (PD)" no metadado | 25 MB | 21.716 polígonos, 73.524 ha, válidos |
| PRODES, série completa | WFS do TerraBrasilis (seção 3) | `dados\prodes_historico\` e `dados\<area>\prodes_ponte.gpkg` | CC BY-SA 4.0 | 12 MB | anos presentes; 2026 preliminar |

### MapBiomas 10 m, Coleção 4 (tentativa em 2026-12-24)

- URL: `https://storage.googleapis.com/mapbiomas-public/initiatives/brasil/lulc_10m/collection4/coverage/brazil_coverage/brazil_coverage-col4_10m_{2024,2025}.tif`: HTTP 403 sem login. Nada baixado. Termos na página do produto: uso público mediante referência (CC BY 4.0).

## Região contígua no leste do MA (24/12/2026)

Ver `docs\regiao_contigua.md`. Sem conta. Em `dados\regiao_ma\`: cerca de 0,36 GB baixados (o restante dos 985 MB são bases geradas).

| Fonte | URL | Camada | Termos | Tamanho | Conferido |
|---|---|---|---|---|---|
| IBGE, API de malhas | `https://servicodados.ibge.gov.br/api/v3/malhas/estados/21` e `/22` (qualidade máxima) | malha municipal de MA e PI; limites dos 6 municípios | ver acima | 2,7 MB (malhas) | o contorno do município central fica coberto pelos 5 vizinhos, todos do MA; limites sem sobreposição |
| FBDS | `https://geo.fbds.org.br/MA/<MUNICIPIO>/USO/` e `/MAPAS/` | uso do solo (shapefile) e legenda (JPG) | "Restrições Legais: Irrestrito" | 268 MB e 19 MB | legenda dos 6: imagens RapidEye de 2013 |
| INPE TerraBrasilis, WFS | `https://terrabrasilis.dpi.inpe.br/geoserver/` | PRODES Cerrado desde 2014 e DETER desde 01/08/2024 | CC BY-SA 4.0 | cerca de 70 MB | mesmos identificadores do PRODES por município e na região |
