# Metodologia do radar de mapa desatualizado (versão 0.1)

Estado: versão 0, escrita em 2026-12-19 a partir de `docs\decisoes.md` e do código em `src\inovacar\`; versão 0.1, no mesmo dia, corrigida conforme `docs\revisao_R0.md` (base MapBiomas, linguagem de acurácia, área da medição, generalização sem recalibrar). Versão anterior em `docs\copias\metodologia_2026-12-19_antes_R0.md`. Onde o texto descreve algo decidido mas ainda não implementado, diz isso. Números que ainda não existem aparecem como `[[NUMERO: descrição]]`. Itens a confirmar aparecem como `[[CONFERIR: o quê]]`. Cada afirmação técnica indica o arquivo de código que a implementa ou o documento de onde vem.

## 1. Pergunta que o radar responde

Onde, dentro de um município, a vegetação nativa que o mapa de referência mostra como existente já não está mais na imagem de satélite recente, e quais imóveis do CAR (Cadastro Ambiental Rural, o registro declaratório dos imóveis rurais) contêm essas áreas?

O radar não diz se a perda é legal ou ilegal. Ele aponta onde olhar primeiro. A decisão sobre autorização, infração ou retificação é do analista estadual (ver seção 11).

## 2. Áreas de estudo e por quê

Fonte: `docs\decisoes.md`, seção "Áreas".

| Papel | Município | Código IBGE | Projeção métrica |
|---|---|---|---|
| Principal (Cerrado) | Lagoa do Mato (MA) | 2105922 | SIRGAS 2000 / UTM 23S, EPSG:31983 |
| Generalização (Mata Atlântica) | Santa Maria de Jetibá (ES) | 3204559 (conferido na API do IBGE, `docs\dados.md`) | SIRGAS 2000 / UTM 24S, EPSG:31984 |

Imóveis do CAR no WFS do Sicar, contagem de 19/12/2026 (`docs\dados.md`): 1.544 em Lagoa do Mato e 5.113 em Santa Maria de Jetibá, todas as situações de cadastro.

Motivo da escolha: o principal tem mudança espalhada em muitos polígonos e muitos imóveis numa só cena de satélite; o segundo tem muita vegetação e serve para medir alarme falso e mostrar que o método vale em outro bioma. Para usar outra área, basta um novo arquivo em `config\<area>.yaml` (lido por `src\inovacar\configuracao.py`), sem mudar o código.

O cálculo de áreas usa projeção métrica (UTM, em metros) e não graus, porque área em graus é distorcida. O EPSG é informado por área na configuração.

## 3. Dados e fontes

Fonte da lista: `docs\decisoes.md`, seção "Dados". O registro detalhado de cada download (URL, data de acesso, tamanho, licença encontrada) fica em `docs\dados.md`, mantido por outro analista. Nesta seção a licença só é afirmada quando conferida lá.

| Dado | Fonte | Uso | Licença ou termos |
|---|---|---|---|
| Imagens Sentinel-2 L2A (reflectância de superfície, 10 m) | Earth Search (catálogo STAC, `https://earth-search.aws.element84.com/v1`, coleção `sentinel-2-l2a`) | Mosaicos das duas épocas | [[CONFERIR: termos do Sentinel-2/Copernicus e do Earth Search, ver docs\dados.md]] |
| Base de vegetação nativa (principal) | MapBiomas Brasil Coleção 10, ano 2024, 30 m, lida de um **espelho público não oficial** no Source Cooperative (mantido pelo WRI, `docs\dados.md` seção 4a). Não conseguimos acesso oficial sem login: o armazenamento público do MapBiomas respondeu 403, e a Coleção 11 oficial (até 2025) exige login na plataforma | Define onde havia vegetação nativa | o espelho declara CC BY-SA 4.0 (o catálogo do Earth Engine lista CC BY 4.0 para o oficial); usamos a mais restritiva. Não foi comparado byte a byte com o arquivo oficial |
| Base de vegetação (teste de sensibilidade) | ESA WorldCover 2021, 10 m (`config\*_worldcover.yaml`) | Rodar o mesmo método com outra base, para ver quanto o resultado depende dela | CC BY 4.0 |
| Desmatamento já mapeado | PRODES 2020 a 2024 (INPE, WFS) | Tirar da base o que já foi desmatado e que o MapBiomas 2024 ainda possa chamar de vegetação (decidido em 19/12; [[CONFERIR: implementado no código]]) | CC BY-SA 4.0 (`docs\dados.md`) |
| Imóveis do CAR | WFS público do Sicar (`geoserver.car.gov.br`) | Só geometria, código do imóvel, área e situação | [[CONFERIR: termos do Sicar, ver docs\dados.md]] |
| Referência de acurácia | PRODES 2025 (INPE, WFS); PRODES 2026, preliminar, para o teste temporal, se for feito (seção 10) | Medir a concordância | CC BY-SA 4.0 (`docs\dados.md`) |
| Conferência auxiliar | DETER (INPE) e MapBiomas Alerta | Só conferência visual, não entram na nota | idem |
| Limite municipal | API de malhas do IBGE | Recorte da área | [[CONFERIR: termos do IBGE, ver docs\dados.md]] |

Cuidados com dados pessoais: do Sicar só se usam geometria, código do imóvel, área e situação. Nome do proprietário, CPF e telefone não são baixados nem gravados. Se aparecerem em alguma tabela, a coluna é descartada (regra do projeto).

O WFS (Web Feature Service) é um serviço que entrega geometrias vetoriais por consulta pela internet.

## 4. Épocas

Fonte: `docs\decisoes.md`, seção "Épocas"; leitura em `src\inovacar\configuracao.py` (classe `Epoca`: um período base e um período final).

- **Produto atual:** união de duas detecções contra a mesma base de junho a agosto de 2024 (ano da base MapBiomas): 2024 x 2025 e 2024 x 2026 (comando `unir`). Cada polígono guarda a época em que apareceu ("2025", "2026" ou "2025 e 2026"). A união é necessária porque área limpa em 2025 que reverdece até 2026 some no par 2024 x 2026 (em Lagoa do Mato, dois terços da perda de 2025; ver `docs\resultados.md`). É o que vai para o mapa e para a fila de imóveis, porque o Briefing pede mapas atuais. Não tem acurácia própria (não há PRODES 2026); vale a concordância medida na validação.
- **Validação:** junho a agosto de 2024 (base) contra junho a agosto de 2025 (final). Serve para calibrar os limiares e medir a concordância com o PRODES 2025 (agosto/2024 a julho/2025). A correspondência é aproximada: todos os polígonos do PRODES 2025 em Lagoa do Mato trazem a mesma data de referência (2025-08-28), não a data do evento, então um corte feito entre junho e agosto de 2024 pode já estar no mosaico base, e um feito depois do mosaico final escapa (`docs\dados.md`). [[NUMERO: parte do PRODES 2025 com data fora da janela, se medida]]
- Os limiares calibrados na validação são aplicados, sem recalibrar, à época atual e ao ES (`docs\decisoes.md`). [[CONFERIR: em 19/12 o código grava `limiares.json` só na pasta da validação e `executar` recalibra no ES; precisa de opção para passar os limiares de Lagoa do Mato]]

As duas épocas são sempre da mesma estação do ano. Motivo: no Cerrado a vegetação seca naturalmente na estiagem, e comparar seca com chuva faria a seca parecer desmatamento. Junho a agosto é estação seca nas duas áreas? [[CONFERIR: regime de chuvas de Santa Maria de Jetibá (ES); a escolha vale para o Cerrado maranhense, a conferir para o ES]].

## 5. Pré-processamento e mosaico sem nuvem

Implementado em `src\inovacar\mosaico.py`.

1. **Busca de cenas.** Para a caixa do município, o catálogo STAC é consultado para o período, com cobertura de nuvem da cena abaixo de 60% (`nuvem_max`) e no máximo 40 cenas, ordenadas das menos para as mais nubladas (`buscar_cenas`). [[NUMERO: nº de cenas realmente usadas por época, vem do relatório JSON do mosaico]]
2. **Leitura de recortes.** Não se baixam cenas inteiras. Os arquivos COG (GeoTIFF organizado para leitura parcial pela internet) são lidos só no recorte da área, em blocos de 512 por 512 pixels, para caber em cerca de 2 a 4 GB de memória. As bandas são reprojetadas para uma grade de 10 m alinhada a múltiplos de 10 m (`grade_alinhada`, `_Cena`, `montar_mosaico`).
3. **Reflectância.** O número digital do L2A é convertido com escala 0,0001 e deslocamento de -0,1; valor 0 vira "sem dado" (`reflectancia`). Escala e deslocamento vêm dos metadados da cena quando existem.
4. **Máscara de nuvem.** Usa-se a camada SCL (Scene Classification Layer, classificação por pixel que acompanha o produto L2A). Ficam descartados os pixels com classes: sem dado (0), saturado (1), sombra de nuvem (3), nuvem média e alta probabilidade (8 e 9), cirro (10) e neve (11) (`SCL_INVALIDOS`, `mascara_scl`).
5. **Mediana por pixel.** Em cada pixel, a mediana dos valores válidos entre todas as cenas, banda a banda. Um pixel só conta numa cena se todas as bandas estiverem válidas (`mediana_mascarada`). A mediana é usada em vez da média porque nuvens e sombras que escaparam da máscara são valores extremos e a mediana os ignora.
6. **Saída.** COG de 16 bits (reflectância vezes 10 000), bandas `red`, `nir` e `swir22`, mais um relatório JSON com período, cenas usadas, percentual de pixels sem dado e mediana de cenas válidas por pixel (`gravar_cog`, `montar_mosaico`). [[NUMERO: percentual de pixels sem dado do mosaico, por área e época]] [[NUMERO: mediana de cenas válidas por pixel, por área e época]]

Pixels sem nenhuma cena válida ficam sem dado e não entram na detecção.

## 6. Índices

Implementado em `src\inovacar\deteccao.py`.

- **NDVI** (índice de vegetação por diferença normalizada) = (infravermelho próximo - vermelho) / (infravermelho próximo + vermelho). Valores altos indicam vegetação verde densa.
- **NBR** (razão normalizada de queima) = (infravermelho próximo - SWIR2) / (infravermelho próximo + SWIR2), sendo SWIR2 a banda de infravermelho de onda curta (B12 do Sentinel-2). Sensível a vegetação queimada ou removida.

Ambos são calculados por pixel para o mosaico base e para o final.

## 7. Regra de detecção de perda

Implementado em `detectar_perda`, `src\inovacar\deteccao.py`.

Um pixel é marcado como perda de vegetação nativa quando as três condições valem ao mesmo tempo:

1. Está em classe de vegetação nativa na base de referência (MapBiomas 2024), segundo a lista `mapbiomas.classes_nativas` da configuração: 3 formação florestal, 4 formação savânica, 5 mangue, 6 floresta alagável, 11 campo alagado, 12 formação campestre, 49 restinga arbórea e 50 restinga herbácea (`mascara_vegetacao`). Campo nativo (12) entra; pastagem (15), silvicultura (9) e mosaico de usos (21) ficam fora. O raster de classes (30 m) é levado à grade de 10 m por vizinho mais próximo (`classes_na_grade`). Da vegetação da base tira-se o que o PRODES 2020 a 2024 já marcou como desmatado (decidido; [[CONFERIR: implementado no código]]). No teste de sensibilidade com o WorldCover, as classes são 10, 20, 90 e 95, sem o campo (30), que ali mistura pasto.
2. O NDVI caiu mais que um limiar entre as duas épocas (NDVI base menos NDVI final).
3. O NDVI final está abaixo de outro limiar (a vegetação não se recuperou nem é densa).

Valores iniciais no código: queda de NDVI acima de 0,25 e NDVI final abaixo de 0,55 (classe `Limiares`). São valores de partida, não resultado. [[NUMERO: limiares escolhidos na calibração, por área]]

O NBR é opcional: se `queda_nbr` for definido, exige também queda de NBR acima dele. Na versão 1 a calibração só ajusta os dois limiares de NDVI; o NBR é calculado e disponível, e seu uso como critério é [[CONFERIR: decidir se entra na regra final ou fica só como apoio]].

## 8. Área mínima e limpeza

Implementado em `limpar_ruido` e `vetorizar`, `src\inovacar\deteccao.py`.

- Operação de abertura 3 por 3 pixels (remove pixels isolados e fios finos).
- Rotulagem das manchas conectadas (incluindo diagonais) e descarte das menores que 1 ha (`AREA_MIN_HA`), isto é, 100 pixels de 10 m.
- Ao vetorizar, polígonos abaixo de 1 ha são descartados de novo, com área calculada em CRS métrico.

Motivo do 1 ha: a base de vegetação (MapBiomas) tem pixel de 30 m e as imagens, 10 m. Cada pixel de 30 m vira 9 de 10 m, e na borda de uma mancha parte desses 9 cai fora da vegetação real; essa faixa de borda seria lida como perda. 1 ha (100 pixels de 10 m, cerca de 11 pixels de 30 m) também fica perto da área mínima que o PRODES consegue mapear (cerca de 1 ha, `docs\dados.md`). Perdas menores que 1 ha ficam fora do radar. Isso é uma escolha de projeto: [[NUMERO: hectares de perda abaixo de 1 ha que ficaram de fora, se medido]].

## 9. Cruzamento com o CAR e priorização

Implementado em `src\inovacar\cruzamento.py`.

1. Os polígonos de perda e os imóveis são levados à projeção métrica da área; geometrias inválidas dos imóveis são corrigidas (`make_valid`).
2. A interseção de cada polígono de perda com cada imóvel dá os hectares de perda por imóvel e o percentual sobre a área do imóvel.
3. Imóveis do CAR frequentemente se sobrepõem. Cada imóvel recebe a sua perda, mas o total geral usa a união dos imóveis para não contar a mesma área duas vezes. O resumo informa as duas somas e uma nota explicando a diferença.
4. Prioridade (`prioridade`): **alta** se perda de 5 ha ou mais, ou 20% ou mais do imóvel; **média** se 1 ha ou mais, ou 5% ou mais; **baixa** nos demais. Esses cortes são regra de organização da lista, definida pelo projeto; não vêm de norma oficial. [[CONFERIR: se algum critério do edital ou da prática do órgão justifica outros cortes]]
5. A lista sai ordenada por hectares de perda, em CSV (sem geometria) e GeoPackage (`gravar`).

Resultados a preencher: [[NUMERO: nº de polígonos de perda]], [[NUMERO: perda total em ha]], [[NUMERO: nº de imóveis com perda]], [[NUMERO: ha de perda em imóveis e fora de imóveis]], [[NUMERO: nº de imóveis por prioridade]].

Perda fora de qualquer imóvel cadastrado também é reportada: pode indicar área sem CAR.

## 10. Calibração, teste e acurácia

Implementado em `src\inovacar\acuracia.py`.

**Divisão em xadrez.** A área é dividida em blocos quadrados de 5 km de lado, alternados como um tabuleiro: os "brancos" servem para escolher os limiares (calibração) e os "pretos" para medir a concordância (teste) (`mascara_xadrez`). O que a divisão garante: a concordância é medida em pixels que não foram usados para escolher os limiares. O que ela não garante: independência total. Blocos vizinhos são parecidos, e um polígono do PRODES pode cruzar a fronteira entre blocos, com uma parte na calibração e outra no teste. Com só dois parâmetros e 30 combinações, o risco de sobreajuste é baixo, mas não zero. Também não é uma fonte independente: o PRODES escolhe os limiares e mede o resultado; a separação é só espacial. [[CONFERIR: se o tamanho de bloco foi alterado no código final]]

**Calibração.** Testa-se uma grade de limiares (queda de NDVI: 0,15 a 0,40; NDVI final: 0,40 a 0,65) e escolhe-se a combinação de maior F1 só na metade de calibração (`escolher_limiares`). F1 é a média harmônica entre precisão e revocação.

**Referência.** PRODES do ano correspondente (`prodes_ano` na configuração), rasterizado na grade de 10 m (`rasterizar_referencia`). A medição vale só dentro do limite do município e onde há dado nas duas épocas, para a previsão e a referência cobrirem a mesma área (`docs\decisoes.md`; [[CONFERIR: em 19/12 o código media no retângulo inteiro, o que baixa a revocação; correção pedida ao desenvolvedor]]).

**Métricas por área** (`metricas`), em pixels de 10 m:
- **Precisão:** da área que o radar marcou, quanto o PRODES também marca. Baixa precisão significa muito alarme falso.
- **Revocação:** da área que o PRODES marca, quanto o radar encontrou. Baixa revocação significa muita perda não detectada.
- **F1:** resumo das duas.

Valores a preencher, sempre os da metade de teste: [[NUMERO: precisão no teste]], [[NUMERO: revocação no teste]], [[NUMERO: F1 no teste]], [[NUMERO: ha previsto, ha de referência e ha em comum]]. Os valores da metade de calibração também são reportados, para mostrar a diferença entre eles e os de teste.

**Recortes do resultado.** Em Lagoa do Mato, os dois maiores polígonos do PRODES 2025 somam 42% da área de referência (`docs\dados.md`), e a métrica por área pode depender quase só deles. Por isso também se reportam: o resultado sem esses dois polígonos; o resultado por classe de tamanho de polígono; a revocação só dentro da máscara de vegetação da base, para separar "o detector não viu" de "a base não cobria". [[NUMERO: métricas sem os dois maiores polígonos]] [[NUMERO: métricas por classe de tamanho]] [[NUMERO: revocação dentro da máscara]]

**Teste temporal (se houver tempo).** Aplicar os limiares calibrados em 2024 x 2025 ao par 2025 x 2026 e comparar com o PRODES 2026, que em 19/12 é preliminar (`docs\dados.md`). Seria validação independente no tempo; se for feito, o número vem com a palavra "preliminar".

**Amostra de pontos conferidos por imagem.** Não implementada no protótipo e fora do cronograma até o envio. Por isso a única medida declarada é a concordância com o PRODES. A amostra de pontos, que mediria a acurácia sem depender do PRODES, é proposta para a Fase 2 (`docs\custo.md`, uso do prêmio).

**Generalização.** O método é aplicado em Santa Maria de Jetibá com os limiares escolhidos em Lagoa do Mato, sem recalibrar, e o resultado é reportado separado. O ES tem só 42 ha de PRODES 2025 em 24 polígonos, o que não sustenta um F1; o teste ali mede alarme falso, não acurácia. [[NUMERO: área marcada no ES e parte fora do PRODES]]

## 11. O que a acurácia significa e não significa

O número reportado é a concordância com o PRODES/INPE, não a "verdade". Nos textos e vídeos ele é dito assim ("coincidiam com o mapa do INPE", "concordância de X% com o INPE"), nunca como "acerto", "eram desmatamento" ou "desmatamento real". Cada área marcada é um indício de perda, não perda comprovada. Em particular:

- O PRODES mapeia corte raso em vegetação primária e tem área mínima própria. Perdas menores, degradação e vegetação secundária ficam fora da referência e contam como falso positivo, mesmo quando o radar acertou (aviso gravado no relatório, `acuracia.py`). A precisão medida tende, então, a ser menor que a real.
- Do mesmo modo, a revocação mede quanto do PRODES o radar achou, não quanto da perda real.
- O PRODES é um mapa produzido por interpretação de imagens, não verificação de campo. Não há verdade de campo neste protótipo.
- A concordância vale para o conjunto de teste, uma metade de uma área, e não garante o mesmo resultado em outro município ou bioma.

## 12. Limitações

1. **30 m contra 10 m.** A base de vegetação (MapBiomas, 30 m) e as imagens (10 m) têm resoluções diferentes; bordas de manchas podem gerar falsos positivos ou negativos. A área mínima de 1 ha mitiga, não elimina.
2. **Base de 2024, de espelho não oficial.** A base é a Coleção 10 do MapBiomas, ano 2024, lida de um espelho de terceiros, sem garantia de ser idêntica ao arquivo oficial. Por isso o produto atual compara junho a agosto de 2024, o ano da base, com 2026: assim a perda de 2024-2025 também entra. Uma perda ocorrida em 2024 antes de junho (entre o mapeamento do MapBiomas e o primeiro mosaico) pode escapar; o PRODES 2020 a 2024 limpa a maior parte desse atraso. A Coleção 11 oficial (até 2025) exige login e não foi usada.
3. **Dependência da base.** O resultado muda com a base escolhida: com o WorldCover 2021, 80,5% do retângulo de Lagoa do Mato é vegetação nativa; com o MapBiomas 2024, 78,1%; no ES, 67,8% contra 42,8% (`docs\dados.md`). O teste de sensibilidade mostra quanto. [[NUMERO: diferença de área marcada entre as duas bases]]
4. **Silvicultura e café.** O MapBiomas separa silvicultura (9) e mosaico de usos (21), que ficam fora da máscara; o WorldCover não separa, e no teste de sensibilidade colheita de eucalipto e café sombreado podem aparecer como indício de perda, sobretudo no ES.
5. **Cerrado na seca.** Em savanas e campos, a vegetação perde folhas na estiagem e o NDVI cai naturalmente. Mesmo comparando a mesma estação, seca excepcional, fogo natural ou manejo de pasto podem ser lidos como perda. Há risco de falso positivo em fisionomias abertas.
6. **Perda não é desmatamento ilegal.** O radar detecta remoção ou queda de vegetação. Não distingue desmatamento autorizado (com autorização de supressão), manejo permitido, queimada, corte de pastagem natural ou supressão irregular. Essa distinção exige cruzar com autorizações, que este protótipo não faz. [[CONFERIR: se há base pública de autorizações de supressão utilizável]]
7. **Nuvens persistentes.** Onde nenhuma cena é válida no período, o pixel fica sem dado e a perda ali não é vista. [[NUMERO: % da área sem dado]]
8. **Imóveis do CAR são declaratórios.** Limites podem estar errados, sobrepostos ou incompletos. A atribuição da perda a um imóvel herda esses erros.
9. **Um par de épocas.** Detecta mudança entre duas imagens-síntese, não a data da perda.
10. **Limiares ajustados em uma área.** Podem não servir em outro bioma sem recalibração.
11. **Dependência de serviços externos** (Earth Search, Sicar, INPE, IBGE), que podem mudar ou ficar fora do ar. O código separa a rede do cálculo para permitir testes offline.

## 13. Cuidados éticos

- Só dados abertos e gratuitos, sem conta pessoal nem aceite de termos em nome de terceiros. O MapBiomas foi lido de espelho público sem login; se um dia for usada a Coleção 11 baixada com conta pessoal, isso será dito junto com a licença.
- Sem nome, CPF ou telefone de proprietários. Os resultados de trabalho identificam imóveis só pelo código do CAR, porque é a chave que a analista usa. **Material público (mapa de demonstração, vídeos, capturas) não mostra o código do imóvel**: os imóveis aparecem como "Imóvel 01, 02..." ou não aparecem.
- A lista é de **priorização para análise**, não de acusação. Um imóvel na lista não é infrator até apuração pelo órgão competente. Saídas e mapas devem trazer esse aviso.
- Falsos positivos têm custo para quem for fiscalizado sem motivo; por isso a acurácia é declarada com os números como vierem, inclusive os ruins, e a precisão é exibida junto com a lista.
- Código aberto sob Apache 2.0 e metodologia pública, para que o método possa ser auditado.

## 14. Reprodutibilidade

Etapas e arquivos: mosaico (`mosaico.py`), detecção (`deteccao.py`), cruzamento (`cruzamento.py`), acurácia (`acuracia.py`), mapa (`mapa.py`), comando único em `cli.py` (subcomandos: mosaico, detectar, cruzar, acuracia, mapa, executar). Parâmetros por área em `config\<area>.yaml`. Testes offline em `tests\`. Os relatórios JSON gravados em cada etapa registram período, cenas e limiares usados.

## Lista de marcadores pendentes

Números: cenas por época; pixels sem dado e cenas válidas por pixel; limiares escolhidos; perda abaixo de 1 ha descartada; resultados do cruzamento (polígonos, ha, imóveis, prioridades); precisão, revocação, F1 e hectares no teste; métricas sem os dois maiores polígonos, por classe de tamanho e dentro da máscara; parte do PRODES 2025 fora da janela; área marcada e alarme falso no ES; diferença entre as bases MapBiomas e WorldCover; % da área sem dado.

A conferir: termos do Sentinel-2, do IBGE e do Sicar (via `docs\dados.md`); estação seca no ES; NBR na regra final; cortes de prioridade; tamanho do bloco do xadrez; base de autorizações de supressão; no código: limpeza da base pelo PRODES 2020 a 2024, medição só dentro do limite do município, limiares da validação aplicados à época atual e ao ES.
