# Metodologia do radar de mapa desatualizado (versão 0.2)

> Este documento cita arquivos de trabalho que não são publicados (como `numeros.md`, `plano.md`, `formulario.md`, `respostas_formulario.md`, `backlog.md`, `log.md` e a pasta `saidas`).

Estado: versão 0, escrita em 2026-12-19 a partir de `docs\decisoes.md` e do código em `src\inovacar\`; versão 0.1, no mesmo dia, corrigida conforme `docs\revisao_R0.md`; versão 0.2, em 2026-12-20, conforme `docs\revisao_R1.md` (item 2): descreve a regra que de fato rodou, com os números conferidos nos relatórios JSON das rodadas (resumidos em `docs\resultados.md`), e inclui o teste temporal contra o PRODES 2026 preliminar. Seção 9A (cruzamento opcional com autorizações de supressão) acrescentada em 2026-12-20; versão anterior em `docs\copias\metodologia_2026-12-20h.md`. Versões anteriores em `docs\copias\metodologia_2026-12-19_antes_R0.md` e `docs\copias\metodologia_2026-12-20b.md`. Cada afirmação técnica indica o arquivo de código que a implementa ou o documento de onde vem. O que não foi medido está dito como "não medido".

## 1. Pergunta que o radar responde

Onde, dentro de um município, a vegetação nativa que o mapa de referência mostra como existente aparece, na imagem de satélite recente, com indício de perda, e quais imóveis do CAR (Cadastro Ambiental Rural, o registro declaratório dos imóveis rurais) contêm essas áreas?

O radar não diz se a perda foi autorizada. Ele aponta onde olhar primeiro. A decisão sobre autorização, infração ou retificação é do analista estadual (ver seção 11).

## 2. Áreas de estudo e por quê

Fonte: `docs\decisoes.md`, seção "Áreas".

| Papel | Município | Código IBGE | Projeção métrica |
|---|---|---|---|
| Principal (Cerrado) | Lagoa do Mato (MA) | 2105922 | SIRGAS 2000 / UTM 23S, EPSG:31983 |
| Generalização (Mata Atlântica) | Santa Maria de Jetibá (ES) | 3204559 (conferido na API do IBGE, `docs\dados.md`) | SIRGAS 2000 / UTM 24S, EPSG:31984 |

Imóveis do CAR no WFS do Sicar, contagem de 19/12/2026 (`docs\dados.md`): 1.544 em Lagoa do Mato e 5.113 em Santa Maria de Jetibá, todas as situações de cadastro.

Motivo da escolha: o principal tem mudança espalhada em muitos polígonos e muitos imóveis numa só cena de satélite; o segundo tem muita vegetação e serve para medir alarme falso em outro bioma. Para usar outra área, basta um novo arquivo em `config\<area>.yaml` (lido por `src\inovacar\configuracao.py`), sem mudar o código.

O cálculo de áreas usa projeção métrica (UTM, em metros) e não graus, porque área em graus é distorcida. O EPSG é informado por área na configuração.

## 3. Dados e fontes

Fonte da lista: `docs\decisoes.md`, seção "Dados". O registro detalhado de cada download (URL, data de acesso, tamanho, licença encontrada) fica em `docs\dados.md`; o resumo de licenças está no `README.md`.

| Dado | Fonte | Uso | Licença ou termos |
|---|---|---|---|
| Imagens Sentinel-2 L2A (reflectância de superfície, 10 m) | Earth Search (catálogo STAC, `https://earth-search.aws.element84.com/v1`, coleção `sentinel-2-l2a`) | Mosaicos das épocas | Aviso legal do Copernicus Sentinel (acesso livre e aberto, segundo o registro da AWS); o PDF do aviso não foi lido (`README.md`) |
| Base de vegetação nativa (principal) | MapBiomas Brasil Coleção 10, ano 2024, 30 m, lida de um **espelho público não oficial** no Source Cooperative (mantido pelo WRI, `docs\dados.md` seção 4a). Não conseguimos acesso oficial sem login: o armazenamento público do MapBiomas respondeu 403, e a Coleção 11 oficial (até 2025) exige login na plataforma | Define onde havia vegetação nativa | o espelho declara CC BY-SA 4.0 (o catálogo do Earth Engine lista CC BY 4.0 para o oficial); usamos a mais restritiva. Não foi comparado byte a byte com o arquivo oficial |
| Base de vegetação (teste de sensibilidade) | ESA WorldCover 2021, 10 m (`config\*_worldcover.yaml`) | Rodar o mesmo método com outra base, para ver quanto o resultado depende dela | CC BY 4.0 |
| Desmatamento já mapeado | PRODES 2020 a 2024 (INPE, WFS) | Tirar da base o que já foi desmatado e que o MapBiomas 2024 ainda possa chamar de vegetação (seção 7) | CC BY-SA 4.0 (`docs\dados.md`) |
| Imóveis do CAR | WFS público do Sicar (`geoserver.car.gov.br`) | Só geometria, código do imóvel, área e situação | Licença ou termos de uso não encontrados; o serviço é aberto, sem autenticação (`README.md`) |
| Referência de concordância | PRODES 2025 (INPE, WFS), para calibrar e medir a validação; PRODES 2026, **preliminar** (classe `d2026`, imagens de 2026-08-12), só para o teste temporal (seção 10) | Medir a concordância | CC BY-SA 4.0 (`docs\dados.md`) |
| Conferência auxiliar | DETER (INPE) e MapBiomas Alerta | Só conferência visual, não entram na nota | idem |
| Limite municipal | API de malhas do IBGE | Recorte da área | Licença aberta explícita não encontrada; vale o "Leia-me" da malha (limite estatístico, não demarcação legal) (`README.md`) |

Cuidados com dados pessoais: do Sicar só se usam geometria, código do imóvel, área e situação. Nome do proprietário, CPF e telefone não são baixados nem gravados. Se aparecerem em alguma tabela, a coluna é descartada (regra do projeto).

O WFS (Web Feature Service) é um serviço que entrega geometrias vetoriais por consulta pela internet.

## 4. Épocas

Fonte: `docs\decisoes.md`, seção "Épocas"; configuração em `config\<area>.yaml` e `src\inovacar\configuracao.py` (classe `Epoca`: um período base e um período final).

- **Validação:** junho a agosto de 2024 (base) contra junho a agosto de 2025 (final). Serve para calibrar os limiares e medir a concordância com o PRODES 2025 (agosto/2024 a julho/2025). A correspondência é aproximada: todos os polígonos do PRODES 2025 em Lagoa do Mato trazem a mesma data de referência (2025-08-28), não a data do evento, então um corte feito entre junho e agosto de 2024 pode já estar no mosaico base, e um feito depois do mosaico final escapa (`docs\dados.md`). Como todos os polígonos têm a mesma data, essa defasagem não é mensurável com o dado disponível.
- **Atual:** junho a agosto de 2024 contra junho a agosto de 2026, com os limiares da validação, sem recalibrar.
- **Produto atual:** união das detecções 2024 x 2025 e 2024 x 2026, contra a mesma base (comando `unir`, `src\inovacar\uniao.py`). Cada polígono guarda a época em que apareceu ("2025", "2026" ou "2025 e 2026"). A união existe porque cerca de dois terços da área marcada em 2025 não aparece no par 2024 x 2026: o NDVI voltou a subir em 2026. Dos 2.253 ha marcados só em 2025, 64% estão no PRODES 2025 ou no 2026 preliminar (perda segundo o INPE, que rebrotou ou deixou de passar nos limiares em 2026); os outros 814 ha não estão em nenhum dos dois e podem ser seca ou ano mais escuro (seção 12, item 12), degradação, corte menor que a unidade mínima do PRODES ou erro do radar, sem como separar (`docs\resultados.md`, "Teste temporal"). O produto vai para o mapa e para a fila de imóveis, porque o Briefing pede mapas atuais.
- **Concordância de cada um.** O número principal é o da validação (detecção 2024 x 2025, metade de teste, F1 0,75; seção 10). O produto tem medida própria, do teste temporal: contra o PRODES 2025 mais o 2026 preliminar, F1 0,74 (seção 10). Um não substitui o outro.
- Os limiares calibrados na validação de Lagoa do Mato são aplicados, sem recalibrar, à época atual e ao ES com a opção `--limiares` (`src\inovacar\cli.py`); cada rodada grava os limiares usados em `limiares_usados.json`, e o ES grava `acuracia_sem_recalibrar.json` com `limiares_calibrados_nesta_rodada: false`.

As épocas são sempre da mesma estação do ano. Motivo: no Cerrado a vegetação seca naturalmente na estiagem, e comparar seca com chuva faria a seca parecer desmatamento. Junho a agosto é estação seca no Cerrado maranhense; para Santa Maria de Jetibá (ES) o regime de chuvas não foi conferido (seção 12, item 5).

## 5. Pré-processamento e mosaico sem nuvem

Implementado em `src\inovacar\mosaico.py`.

1. **Busca de cenas.** Para a caixa do município, o catálogo STAC é consultado para o período, com cobertura de nuvem da cena abaixo de 60% (`nuvem_max`) e no máximo 40 cenas, ordenadas das menos para as mais nubladas (`buscar_cenas`). Cenas usadas (base / final): 18 / 23 em Lagoa do Mato (validação), 18 / 24 (atual) e 54 / 57 em Santa Maria de Jetibá (`mosaico_*.json`, `docs\resultados.md`).
2. **Leitura de recortes.** Não se baixam cenas inteiras. Os arquivos COG (GeoTIFF organizado para leitura parcial pela internet) são lidos só no recorte da área, em blocos de 512 por 512 pixels, para caber em cerca de 2 a 4 GB de memória. As bandas são reprojetadas para uma grade de 10 m alinhada a múltiplos de 10 m (`grade_alinhada`, `_Cena`, `montar_mosaico`).
3. **Reflectância.** O número digital do L2A é convertido com escala 0,0001 e deslocamento de -0,1; valor 0 vira "sem dado" (`reflectancia`). Escala e deslocamento vêm dos metadados da cena quando existem.
4. **Máscara de nuvem.** Usa-se a camada SCL (Scene Classification Layer, classificação por pixel que acompanha o produto L2A). Ficam descartados os pixels com classes: sem dado (0), saturado (1), sombra de nuvem (3), nuvem média e alta probabilidade (8 e 9), cirro (10) e neve (11) (`SCL_INVALIDOS`, `mascara_scl`).
5. **Mediana por pixel.** Em cada pixel, a mediana dos valores válidos entre todas as cenas, banda a banda. Um pixel só conta numa cena se todas as bandas estiverem válidas (`mediana_mascarada`). A mediana é usada em vez da média porque nuvens e sombras que escaparam da máscara são valores extremos e a mediana os ignora.
6. **Saída.** COG de 16 bits (reflectância vezes 10 000), bandas `red`, `nir` e `swir22`, mais um relatório JSON com período, cenas usadas, percentual de pixels sem dado e mediana de cenas válidas por pixel (`gravar_cog`, `montar_mosaico`). A versão atual do código grava também duas bandas extras (percentil 25 no tempo do NDVI e do NBR calculados cena a cena, `BANDAS_EXTRAS`), que a regra de detecção atual não usa (`deteccao.indices` lê só as três primeiras); os mosaicos da validação têm só as três bandas. Pixels sem dado: 0,0% em todos os mosaicos das rodadas; mediana de cenas válidas por pixel (base / final): 18 / 22 em Lagoa do Mato (validação) e 11 / 9 no ES (`docs\resultados.md`).

Pixels sem nenhuma cena válida ficam sem dado e não entram na detecção nem na medição.

## 6. Índices

Implementado em `src\inovacar\deteccao.py`.

- **NDVI** (índice de vegetação por diferença normalizada) = (infravermelho próximo - vermelho) / (infravermelho próximo + vermelho). Valores altos indicam vegetação verde densa.
- **NBR** (razão normalizada de queima) = (infravermelho próximo - SWIR2) / (infravermelho próximo + SWIR2), sendo SWIR2 a banda de infravermelho de onda curta (B12 do Sentinel-2). Sensível a vegetação queimada ou removida.

Ambos são calculados por pixel para o mosaico base e para o final.

## 7. Regra de detecção de perda

Implementado em `detectar_perda` e `preparar_entradas`, `src\inovacar\deteccao.py`; limiares usados em `saidas\lagoa_do_mato\validacao\limiares.json`.

**Vegetação da base.** Um pixel só pode ser marcado se estiver em classe de vegetação nativa na base de referência (MapBiomas 2024), segundo a lista `classes_nativas` da configuração: 3 formação florestal, 4 formação savânica, 5 mangue, 6 floresta alagável, 11 campo alagado, 12 formação campestre, 49 restinga arbórea e 50 restinga herbácea (`mascara_vegetacao`). Campo nativo (12) entra; pastagem (15), silvicultura (9) e mosaico de usos (21) ficam fora. O raster de classes (30 m) é levado à grade de 10 m por vizinho mais próximo (`classes_na_grade`). Da vegetação da base tira-se o que o PRODES de anos anteriores ao de referência já marcou como desmatado, isto é, 2020 a 2024 nos arquivos usados (`cli._entradas`, `acuracia.anteriores`, parâmetro `excluir` de `preparar_entradas`). No teste de sensibilidade com o WorldCover, as classes são 10, 20, 90 e 95, sem o campo (30), que ali mistura pasto.

**Duas camadas, unidas.** Um pixel de vegetação da base é marcado como indício de perda se cair em pelo menos uma das camadas:

1. **Camada NDVI (qualquer tamanho):** queda de NDVI (base menos final) acima de **0,30** e NDVI final abaixo de **0,50** (a vegetação não se recuperou nem é densa). Depois da limpeza (seção 8), ficam manchas de 1 ha ou mais.
2. **Camada NBR (só manchas grandes):** queda de NBR acima de **0,30** e NBR final abaixo de **0,20**, mantidas só as manchas de **12 ha ou mais**. Pega perdas grandes com queda de NDVI mais fraca, que o NBR marca melhor (`docs\experimentos_deteccao.md`).

Os valores de partida no código (classe `Limiares`: 0,25 e 0,55, camada NBR desligada) não são os usados; os usados saíram da calibração (seção 10) e são os mesmos na validação, na época atual, no produto e no ES (`limiares_usados.json`). A classe aceita também uma exigência de queda de NBR na primeira camada (`queda_nbr`), que não foi usada.

## 8. Área mínima e limpeza

Implementado em `limpar_ruido` e `vetorizar`, `src\inovacar\deteccao.py`.

- Operação de abertura 3 por 3 pixels em cada camada (remove pixels isolados e fios finos).
- Rotulagem das manchas conectadas (incluindo diagonais) e descarte das menores que 1 ha (`AREA_MIN_HA`), isto é, 100 pixels de 10 m; na camada NBR, das menores que 12 ha.
- Ao vetorizar, polígonos abaixo de 1 ha são descartados de novo, com área calculada em CRS métrico.

Motivo do 1 ha: a base de vegetação (MapBiomas) tem pixel de 30 m e as imagens, 10 m. Cada pixel de 30 m vira 9 de 10 m, e na borda de uma mancha parte desses 9 cai fora da vegetação real; essa faixa de borda seria lida como perda. 1 ha (100 pixels de 10 m, cerca de 11 pixels de 30 m) também fica perto da área mínima que o PRODES consegue mapear (cerca de 1 ha, `docs\dados.md`). Perdas menores que 1 ha ficam fora do radar, por escolha de projeto; quanto delas ficou de fora não foi medido.

## 9. Cruzamento com o CAR, priorização e base atualizada

Implementado em `src\inovacar\cruzamento.py`.

1. Os polígonos de perda e os imóveis são levados à projeção métrica da área; geometrias inválidas dos imóveis são corrigidas (`make_valid`).
2. A interseção de cada polígono de perda com cada imóvel dá os hectares de indício por imóvel e o percentual sobre a área do imóvel.
3. Imóveis do CAR frequentemente se sobrepõem. Cada imóvel recebe a sua parte, mas o total geral usa a união dos imóveis para não contar a mesma área duas vezes. O resumo informa as duas somas e uma nota explicando a diferença.
4. Prioridade (`prioridade`): **alta** se indício de 5 ha ou mais, ou 20% ou mais do imóvel; **média** se 1 ha ou mais, ou 5% ou mais; **baixa** nos demais. Esses cortes são regra de organização da lista, definida pelo projeto; não vêm de norma oficial nem de prática de órgão estadual consultada.
5. A lista sai ordenada por hectares de indício, em CSV (sem geometria) e GeoPackage (`gravar`).

Resultados em Lagoa do Mato (`resumo.json` de `saidas\lagoa_do_mato\validacao` e `saidas\lagoa_do_mato\produto`):

| Número | Validação (2024 x 2025) | Produto (união 2025 e 2026) |
|---|---|---|
| Polígonos de indício de perda | 324 | 419 |
| Área com indício | 5.964,4 ha | 7.453,6 ha |
| Dentro / fora de imóveis do CAR | 4.209,0 / 1.755,5 ha | 5.585,5 / 1.868,0 ha |
| Imóveis analisados / com indício | 1.544 / 272 | 1.544 / 382 |
| Prioridade alta / média / baixa | 83 / 97 / 92 | 129 / 121 / 132 |

Indício fora de qualquer imóvel cadastrado também é reportado: pode indicar área sem CAR.

**Base atualizada.** O comando `base` (`src\inovacar\base_atualizada.py`) grava a base de vegetação atualizada, isto é, a base menos as áreas de indício de perda, em GeoTIFF COG de 10 m (`base_atualizada.tif`), com o índice de defasagem (indício dividido pela vegetação da base): 2,7% na validação e 3,4% no produto em Lagoa do Mato (`base_atualizada.json` de cada rodada). Não é um mapa novo de todas as classes: só retira a vegetação nativa com indício de perda.

## 9A. Cruzamento com autorizações de supressão (opcional)

Implementado em `src\inovacar\autorizacoes.py` (regra) e `src\inovacar\fontes.py` (leitura), acrescentado em 2026-12-20. Etapa opcional, depois de `cruzar`: subcomando `autorizacoes`, ou `--com-autorizacoes` em `executar`, `mapa` e `relatorio`. Pesquisa de fontes em `docs\evolucao_autorizacoes.md`.

- **Fonte.** Camada WFS pública do Sinaflor (Ibama), servida pela Pamgia: `sinaflor_proj_externo_merge_a`, sem conta nem chave. O programa baixa as autorizações da caixa do município (`--baixar-autorizacoes` força baixar de novo), grava em `dados\<area>\autorizacoes.gpkg` e anota a fonte, a data da consulta e se o número baixado bate com a contagem do servidor.
- **Dados pessoais.** Na leitura ficam só número, tipo, órgão, município, UF, datas de validade, status, número do CAR, área e geometria. Nome do detentor, CPF/CNPJ e nome do empreendimento são descartados (o Ibama já os mascara). A saída não traz dado do detentor nem número de CAR da autorização.
- **Quais autorizações contam.** Só uso alternativo do solo e supressão de vegetação (UAS/ASV); manejo e outros tipos são ignorados. Canceladas, suspensas, revogadas ou anuladas são ignoradas.
- **Vigência.** A autorização conta como vigente se a sua validade (`dt_valid_inicio` a `dt_valid_fim`) se sobrepõe à janela em que a perda pode ter ocorrido: do fim do período da imagem-base ao fim do período da detecção mais cedo em que o polígono aparece (no produto, a de 2025 se o polígono aparece em 2025). A data da perda só é conhecida com resolução de meses.
- **Classes, por polígono de indício**, pela fração da área coberta pela união das autorizações:
  - **com autorização registrada**: 80% ou mais coberto por autorização vigente;
  - **parcial / a conferir**: entre 10% e 80%, ou área coberta por autorização sem data de validade;
  - **sem autorização encontrada nas bases consultadas**: menos de 10% coberto, somando vigentes e sem data.
  Os limites de 80% e 10% são escolha do projeto, não norma. A fração coberta por autorização fora da validade é registrada à parte. Por imóvel, a fila ganha os hectares de cada classe e a classe predominante. Saídas: `perda_autorizacao.gpkg`, `autorizacoes_resumo.json` e colunas novas em `imoveis_prioridade.csv`/`.gpkg`.
- **Linguagem.** A saída diz "sem autorização encontrada nas bases consultadas", nunca "ilegal", "irregular" ou "infrator". Autorização registrada não atesta regularidade, e ausência de registro não prova irregularidade; quem decide é o órgão ambiental. O resumo grava essa frase junto com os números.
- **Limitações.** (1) No MA os polígonos de autorização são poucos e grandes (em Lagoa do Mato, mediana de cerca de 626 ha, `docs\evolucao_autorizacoes.md` seção 2.2): podem cobrir mais do que foi de fato suprimido e gerar falso "com autorização". (2) Autorizações estaduais ou municipais que não chegam ao Sinaflor, só em papel ou Diário Oficial, ficam invisíveis e caem em "sem autorização encontrada". (3) Atraso de registro: a perda mais recente tende a parecer sem autorização. (4) Só aparecem autorizações com status "emitida"; não há informação de renovação, e uma cancelada some entre uma consulta e outra (por isso a data da consulta é gravada). (5) Duplicações no Sinaflor apontadas pelo Ibama em 2025 (não medidas em MA e ES). (6) Não foi encontrado texto de licença ou termos de uso da camada da Pamgia; até isso ser conferido, o arquivo baixado não é redistribuído. (7) Embargos ainda não entram: não foi confirmado serviço aberto com polígono.
- **Uso público.** Decisão de 2026-12-20 (`log.md`): as classes e os números por classe ficam **só no relatório e no mapa internos** (com `--com-autorizacoes`). O mapa anônimo, o site, os vídeos e o formulário **não** mostram classes nem números do cruzamento, porque, num município nomeado, "sem autorização encontrada" seria lido como acusação. Em material público, o cruzamento aparece só como proposta da Fase 2 e "em teste no protótipo". Números internos de Lagoa do Mato: `docs\numeros.md` seção 13.

## 10. Calibração, teste e concordância

Implementado em `src\inovacar\acuracia.py`.

**Divisão em xadrez.** A área é dividida em blocos quadrados de 5 km de lado (`bloco_m`, padrão 5.000 m, registrado em `bloco_xadrez_m`), alternados como um tabuleiro: os "brancos" servem para escolher os limiares (calibração) e os "pretos" para medir a concordância (teste) (`mascara_xadrez`). O que a divisão garante: a concordância é medida em pixels que não foram usados para escolher os limiares. O que ela não garante: independência total. Blocos vizinhos são parecidos, e um polígono do PRODES pode cruzar a fronteira entre blocos, com uma parte na calibração e outra no teste. Também não é uma fonte independente: o PRODES escolhe os limiares e mede o resultado; a separação é só espacial.

**Calibração em duas etapas** (`escolher_limiares`), sempre pelo maior F1 só na metade de calibração, contra o PRODES 2025. F1 é a média harmônica entre precisão e revocação.
1. Camada NDVI: grade de 30 combinações, queda de NDVI de 0,15 a 0,40 (6 valores) e NDVI final de 0,40 a 0,65 (5 valores). Escolhidos: 0,30 e 0,50.
2. Camada NBR, com a etapa 1 fixa: grade de 80 combinações, queda de NBR de 0,25 a 0,40 (4 valores), NBR final de 0,05 a 0,30 (5 valores) e tamanho mínimo da mancha de 3, 5, 8 ou 12 ha. A camada só entra se subir o F1 da calibração em pelo menos 0,005. Escolhidos: 0,30, 0,20 e 12 ha.

Ao todo, quatro limiares e um tamanho mínimo, escolhidos entre 110 combinações (`busca_na_calibracao` em `acuracia.json`). O risco de sobreajuste é baixo, mas não zero; a diferença entre a calibração (F1 0,79) e o teste (F1 0,75) dá uma ideia dele.

**Referência.** PRODES do ano correspondente (`prodes_ano` na configuração, 2025), rasterizado na grade de 10 m (`rasterizar_referencia`). A medição vale só dentro do limite do município e onde há dado nas duas épocas (`avaliar`, parâmetro `dentro`), para a previsão e a referência cobrirem a mesma área: 151.275,9 ha avaliados em Lagoa do Mato e 73.526,8 ha no ES (`area_avaliada_ha`).

**Métricas por área** (`metricas`), em pixels de 10 m:
- **Precisão:** da área que o radar marcou, quanto o PRODES também marca. Baixa precisão significa muito alarme falso.
- **Revocação:** da área que o PRODES marca, quanto o radar encontrou. Baixa revocação significa muita perda não detectada.
- **F1:** resumo das duas.

**Resultado principal: Lagoa do Mato, detecção 2024 x 2025, metade de teste** (`saidas\lagoa_do_mato\validacao\acuracia.json`, `docs\resultados.md`): precisão 0,75, revocação 0,74, F1 0,75; 2.859,0 ha previstos, 2.921,8 ha de referência e 2.158,2 ha em comum. Na metade de calibração, F1 0,79 (otimista, não é a medida declarada).

**Recortes do resultado.** Em Lagoa do Mato, os dois maiores polígonos do PRODES 2025 somam 42% da área de referência, e a métrica por área pode depender muito deles. Por isso também se reportam (`metricas_detalhadas`):
- sem esses dois polígonos, no teste: F1 0,72 (precisão 0,69, revocação 0,76);
- revocação por tamanho do polígono do PRODES (área toda; teste entre parênteses): menor que 5 ha, 0,31 (0,35), em 159 polígonos; 5 a 50 ha, 0,53 (0,49), em 102; maior que 50 ha, 0,83 (0,81), em 21;
- revocação só dentro da vegetação da base, no teste: 0,76, para separar "o detector não viu" de "a base não cobria".

**Teste temporal do produto, contra o PRODES 2026 preliminar** (`docs\resultados.md`, seção "Teste temporal"; números em `saidas\exp_prodes2026\resultado.json`, cálculo do analista com as funções `rasterizar_referencia` e `metricas`). O produto (união, 7.453,6 ha) foi comparado com o PRODES 2025 mais o PRODES 2026 **preliminar** (ago/2025 a jul/2026, 2.264,1 ha no município), no município todo: precisão 0,78, revocação 0,70, F1 0,74. O PRODES 2026 não entrou em nenhuma calibração, então a medida testa os limiares num ano que não serviu para ajustá-los. Ressalvas: o PRODES 2026 é preliminar; a medida é no município todo, que inclui a metade em que os limiares foram ajustados contra o PRODES 2025 (nas metades, só como conferência: calibração F1 0,75, teste F1 0,73); os dois maiores polígonos do PRODES 2025 não foram removidos. A comparação do produto com o PRODES 2026 sozinho não é citada, porque o produto carrega também a perda de 2025, que não pertence a esse ciclo.

**Amostra de pontos conferidos por imagem.** O código existe: `amostrar` sorteia pontos estratificados (indício de perda, vegetação estável, outros) e gera imagens antes e depois para rotular; `acuracia-pontos` lê os rótulos e calcula a exatidão ajustada por área pelo estimador de Olofsson et al. (2014) (`src\inovacar\amostragem.py`). A rotulagem não foi feita; até ela existir, as medidas declaradas são as de concordância com o PRODES. Ela mediria a acurácia sem depender do PRODES, mas com imagem Sentinel-2, não alta resolução nem campo.

**Generalização (ES).** O método foi aplicado em Santa Maria de Jetibá com os limiares de Lagoa do Mato, sem recalibrar (`--limiares`), e o resultado é reportado separado (`saidas\santa_maria_de_jetiba\validacao\acuracia_sem_recalibrar.json`, `docs\resultados.md`). O radar marcou 24,7 ha em 14 polígonos; o PRODES 2025 tem 41,6 ha em 45 polígonos na área (43 menores que 5 ha, 2 de 5 a 50 ha); 7,4 ha coincidem. Precisão 0,30, revocação 0,18, F1 0,22. Com uma referência tão pequena e quase toda em manchas menores que 5 ha, o F1 de 0,22 é pouco robusto: serve como sinal de que os limiares não se transferem bem, não como medida firme. Leitura pelo lado do alarme: 17,3 ha de indício sem coincidência com o PRODES em 73.526,8 ha avaliados (0,024%).

## 11. O que a concordância significa e não significa

O número reportado é a concordância com o PRODES/INPE, não a "verdade". Nos textos e vídeos ele é dito assim ("coincidiam com o mapa do INPE", "concordância de X% com o INPE"), nunca como "acerto", "eram desmatamento" ou "desmatamento real". Cada área marcada é um indício de perda, não perda comprovada. Em particular:

- O PRODES mapeia corte raso em vegetação primária e tem área mínima própria. Perdas menores, degradação e vegetação secundária ficam fora da referência e contam como falso positivo, mesmo quando houve perda de fato (aviso gravado no relatório, `acuracia.py`). A precisão medida pode, então, ser menor que a real; o PRODES também erra, e não houve conferência independente.
- Do mesmo modo, a revocação mede quanto do PRODES o radar achou, não quanto da perda real.
- O PRODES é um mapa produzido por interpretação de imagens, não verificação de campo. Não há verdade de campo neste protótipo.
- A concordância vale para Lagoa do Mato (metade de teste em 2024 x 2025; município todo no teste temporal) e não garante o mesmo resultado em outro município ou bioma (o ES mostra isso, seção 10).

## 12. Limitações

1. **30 m contra 10 m.** A base de vegetação (MapBiomas, 30 m) e as imagens (10 m) têm resoluções diferentes; bordas de manchas podem gerar falsos positivos ou negativos. A área mínima de 1 ha mitiga, não elimina.
2. **Base de 2024, de espelho não oficial.** A base é a Coleção 10 do MapBiomas, ano 2024, lida de um espelho de terceiros, sem garantia de ser idêntica ao arquivo oficial. Por isso as duas comparações partem de junho a agosto de 2024, o ano da base: assim a perda desde 2024 entra. Uma perda ocorrida em 2024 antes de junho (entre o mapeamento do MapBiomas e o primeiro mosaico) pode escapar; o PRODES 2020 a 2024, retirado da base, cobre a maior parte desse atraso. A Coleção 11 oficial (até 2025) exige login e não foi usada.
3. **Dependência da base.** O resultado muda com a base escolhida: com o WorldCover 2021, 80,5% do retângulo de Lagoa do Mato é vegetação nativa; com o MapBiomas 2024, 78,1%; no ES, 67,8% contra 42,8% (`docs\dados.md`). Em Lagoa do Mato, com os mesmos limiares e mosaicos, o WorldCover deu 6.033,6 ha de indício contra 5.964,4 ha com o MapBiomas, e F1 na área toda de 0,78 contra 0,77 (`docs\resultados.md`). Isso vale para este município; a medida é na área toda (inclui a metade de calibração) e os limiares saíram da rodada MapBiomas. Outras bases, como a oficial de um estado, não foram testadas.
4. **Silvicultura e café.** O MapBiomas separa silvicultura (9) e mosaico de usos (21), que ficam fora da máscara; o WorldCover não separa, e no teste de sensibilidade colheita de eucalipto e café sombreado podem aparecer como indício de perda, sobretudo no ES.
5. **Cerrado na seca, e a estação no ES.** Em savanas e campos, a vegetação perde folhas na estiagem e o NDVI cai naturalmente. Mesmo comparando a mesma estação, seca excepcional, fogo natural ou manejo de pasto podem ser lidos como perda. Há risco de falso positivo em fisionomias abertas. Para Santa Maria de Jetibá, não foi conferido se junho a agosto é a estação seca.
6. **Perda não prova irregularidade.** O radar detecta remoção ou queda de vegetação. Não distingue desmatamento autorizado (com autorização de supressão), manejo permitido, queimada, corte de pastagem natural ou supressão irregular. Essa distinção exige cruzar com autorizações: o protótipo tem um cruzamento opcional com o Sinaflor (seção 9A), que só diz se há autorização registrada nas bases consultadas, não se a perda é legal.
7. **Nuvens persistentes.** Onde nenhuma cena é válida no período, o pixel fica sem dado e a perda ali não é vista. Nas rodadas feitas, a parte sem dado foi 0,0% (seção 5); em áreas mais nubladas pode não ser.
8. **Imóveis do CAR são declaratórios.** Limites podem estar errados, sobrepostos ou incompletos. A atribuição do indício a um imóvel herda esses erros.
9. **Pares de épocas.** Detecta mudança entre imagens-síntese, não a data da perda.
10. **Limiares ajustados em uma área.** No ES, sem recalibrar, a revocação foi 0,18 (seção 10). Outro bioma pede limiares próprios.
11. **Dependência de serviços externos** (Earth Search, Sicar, INPE, IBGE), que podem mudar ou ficar fora do ar. O código separa a rede do cálculo para permitir testes offline.
12. **Mosaico de 2025 escuro.** O mosaico final de 2025 em Lagoa do Mato é mais escuro em todas as classes (NDVI médio da vegetação fora do PRODES: 0,713 em 2024, 0,584 em 2025, 0,682 em 2026; aproximação do analista, `docs\resultados.md`). Está em verificação se é efeito regional (seca, fumaça) ou de processamento. Se for regional, parte da queda de 2025 pode não ser perda: é o caso possível de parte dos 814 ha marcados só em 2025 e ausentes do PRODES (seção 4), embora 77,6% da área detectada na validação caia no PRODES 2025.
13. **Limiares de um ano escuro aplicados a 2026.** Os limiares foram calibrados no par 2024 x 2025 e aplicados a 2026. O teste temporal (seção 10) dá F1 0,74 para o produto contra o PRODES 2025 e 2026 preliminar, mas a detecção 2024 x 2026 sozinha acha só 37% dessa referência, porque o NDVI de 2026 volta em parte das áreas; por isso o produto usa a união.
14. **Amazônia: não funcionou no município testado.** Em Itanhangá (MT), a F1 contra o PRODES 2025 foi 0,00 com os limiares do Cerrado e 0,07 na metade de teste recalibrada. A vegetação caiu entre agosto e outubro e já estava verde no inverno seguinte. Uma imagem do fim da seca encontra a perda, mas confunde fogo com corte (`docs/resultados.md`).

## 13. Cuidados éticos

- Só dados abertos e gratuitos, sem conta pessoal nem aceite de termos em nome de terceiros. O MapBiomas foi lido de espelho público sem login; se um dia for usada a Coleção 11 baixada com conta pessoal, isso será dito junto com a licença.
- Sem nome, CPF ou telefone de proprietários. Os resultados de trabalho identificam imóveis só pelo código do CAR, porque é a chave que a analista usa. **Material público (mapa de demonstração, vídeos, capturas) não mostra o código do imóvel**: os imóveis aparecem como "Imóvel 01, 02..." ou não aparecem.
- Trocar o código por "Imóvel 01" não basta: o contorno e a área de um imóvel grande permitem achá-lo no Sicar público. Por isso o material público não dá zoom no contorno de um imóvel, não informa a área do imóvel e não combina município com tamanho do imóvel; mostra as manchas de indício sem o limite do imóvel.
- A lista é de **priorização para análise**, não de acusação. Um imóvel na lista não é infrator até apuração pelo órgão competente. Saídas e mapas devem trazer esse aviso.
- Falsos positivos têm custo para quem for fiscalizado sem motivo; por isso a concordância é declarada com os números como vieram, inclusive os ruins, e a precisão é exibida junto com a lista.
- Código aberto sob Apache 2.0 e metodologia pública, para que o método possa ser auditado.

## 14. Reprodutibilidade

Etapas e arquivos: mosaico (`mosaico.py`), detecção (`deteccao.py`), cruzamento (`cruzamento.py`), concordância (`acuracia.py`), base atualizada (`base_atualizada.py`), união das épocas (`uniao.py`), mapa (`mapa.py`), relatório (`relatorio.py`), amostra de pontos (`amostragem.py`). Comando único em `cli.py`, com os subcomandos `mosaico`, `rgb`, `detectar`, `cruzar`, `acuracia`, `mapa`, `base`, `relatorio`, `executar`, `unir`, `amostrar`, `acuracia-pontos` e `autorizacoes` (opcional, seção 9A) (o `README.md` mostra a sequência que gera o produto). Parâmetros por área em `config\<area>.yaml`. Testes offline em `tests\`. Os relatórios JSON gravados em cada etapa registram período, cenas e limiares usados. O teste temporal foi feito por script do analista fora do pacote (`saidas\exp_prodes2026\analise.py`), com as funções do pacote.

## 15. O que ainda não foi medido

- Acurácia por amostra de pontos (código pronto, rotulagem não feita).
- Se o mosaico de 2025 escuro é efeito regional ou de processamento (seção 12, item 12); o que são os 814 ha marcados só em 2025 e ausentes do PRODES.
- Concordância com o PRODES 2026 consolidado (hoje só preliminar).
- Perda abaixo de 1 ha descartada pela área mínima.
- Estação seca no ES; termos de uso do Sicar, do IBGE e da camada do Sinaflor (Pamgia); atraso de registro e duplicações no Sinaflor; embargos com polígono.
- Tempo de uma rodada sozinha: os tempos medidos foram com outras rodadas em paralelo (`docs\resultados.md`, "Tempo, memória e disco").
