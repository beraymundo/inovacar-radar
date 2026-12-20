# Metodologia do radar de mapa desatualizado (versão 0)

Estado: versão 0, escrita em 2026-12-19 a partir de `docs\decisoes.md` e do código em `src\inovacar\`. Números que ainda não existem aparecem como `[[NUMERO: descrição]]`. Itens a confirmar aparecem como `[[CONFERIR: o quê]]`. Cada afirmação técnica indica o arquivo de código que a implementa ou o documento de onde vem.

## 1. Pergunta que o radar responde

Onde, dentro de um município, a vegetação nativa que o mapa de referência mostra como existente já não está mais na imagem de satélite recente, e quais imóveis do CAR (Cadastro Ambiental Rural, o registro declaratório dos imóveis rurais) contêm essas áreas?

O radar não diz se a perda é legal ou ilegal. Ele aponta onde olhar primeiro. A decisão sobre autorização, infração ou retificação é do analista estadual (ver seção 11).

## 2. Áreas de estudo e por quê

Fonte: `docs\decisoes.md`, seção "Áreas".

| Papel | Município | Código IBGE | Projeção métrica |
|---|---|---|---|
| Principal (Cerrado) | Lagoa do Mato (MA) | 2105922 | SIRGAS 2000 / UTM 23S, EPSG:31983 |
| Generalização (Mata Atlântica) | Santa Maria de Jetibá (ES) | [[CONFERIR: código IBGE no site do IBGE]] | SIRGAS 2000 / UTM 24S, EPSG:31984 |

Motivo da escolha: o principal tem mudança espalhada em muitos polígonos e muitos imóveis numa só cena de satélite; o segundo tem muita vegetação e serve para medir alarme falso e mostrar que o método vale em outro bioma. Para usar outra área, basta um novo arquivo em `config\<area>.yaml` (lido por `src\inovacar\configuracao.py`), sem mudar o código.

O cálculo de áreas usa projeção métrica (UTM, em metros) e não graus, porque área em graus é distorcida. O EPSG é informado por área na configuração.

## 3. Dados e fontes

Fonte da lista: `docs\decisoes.md`, seção "Dados". O registro detalhado de cada download (URL, data de acesso, tamanho, licença encontrada) fica em `docs\dados.md`, mantido por outro analista. Nesta seção a licença só é afirmada quando conferida lá.

| Dado | Fonte | Uso | Licença ou termos |
|---|---|---|---|
| Imagens Sentinel-2 L2A (reflectância de superfície, 10 m) | Earth Search (catálogo STAC, `https://earth-search.aws.element84.com/v1`, coleção `sentinel-2-l2a`) | Mosaicos das duas épocas | [[CONFERIR: termos do Sentinel-2/Copernicus e do Earth Search, ver docs\dados.md]] |
| Base de vegetação nativa | MapBiomas, coleção mais recente, último ano publicado | Define onde havia vegetação nativa | [[CONFERIR: licença MapBiomas, ver docs\dados.md]] |
| Imóveis do CAR | WFS público do Sicar (`geoserver.car.gov.br`) | Só geometria, código do imóvel, área e situação | [[CONFERIR: termos do Sicar, ver docs\dados.md]] |
| Referência de acurácia | PRODES (INPE, WFS) | Medir acerto | [[CONFERIR: termos do INPE, ver docs\dados.md]] |
| Conferência auxiliar | DETER (INPE) e MapBiomas Alerta | Só conferência visual, não entram na nota | idem |
| Limite municipal | API de malhas do IBGE | Recorte da área | [[CONFERIR: termos do IBGE, ver docs\dados.md]] |

Cuidados com dados pessoais: do Sicar só se usam geometria, código do imóvel, área e situação. Nome do proprietário, CPF e telefone não são baixados nem gravados. Se aparecerem em alguma tabela, a coluna é descartada (regra do projeto).

O WFS (Web Feature Service) é um serviço que entrega geometrias vetoriais por consulta pela internet.

## 4. Épocas

Fonte: `docs\decisoes.md`, seção "Épocas"; leitura em `src\inovacar\configuracao.py` (classe `Epoca`: um período base e um período final).

- **Validação:** junho a agosto de 2024 (base) contra junho a agosto de 2025 (final). Corresponde aproximadamente ao ano PRODES 2025 (agosto/2024 a julho/2025). A correspondência é aproximada: o PRODES usa agosto a julho e as imagens vão até agosto de 2025.
- **Produto atual:** junho a agosto de 2025 contra junho a agosto de 2026.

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

1. Está em classe de vegetação nativa na base de referência (MapBiomas), segundo a lista `classes_nativas` da configuração: floresta, savana, campo e outras formações naturais não florestais (`mascara_vegetacao`). O raster de classes (30 m) é levado à grade de 10 m por vizinho mais próximo (`classes_na_grade`).
2. O NDVI caiu mais que um limiar entre as duas épocas (NDVI base menos NDVI final).
3. O NDVI final está abaixo de outro limiar (a vegetação não se recuperou nem é densa).

Valores iniciais no código: queda de NDVI acima de 0,25 e NDVI final abaixo de 0,55 (classe `Limiares`). São valores de partida, não resultado. [[NUMERO: limiares escolhidos na calibração, por área]]

O NBR é opcional: se `queda_nbr` for definido, exige também queda de NBR acima dele. Na versão 1 a calibração só ajusta os dois limiares de NDVI; o NBR é calculado e disponível, e seu uso como critério é [[CONFERIR: decidir se entra na regra final ou fica só como apoio]].

## 8. Área mínima e limpeza

Implementado em `limpar_ruido` e `vetorizar`, `src\inovacar\deteccao.py`.

- Operação de abertura 3 por 3 pixels (remove pixels isolados e fios finos).
- Rotulagem das manchas conectadas (incluindo diagonais) e descarte das menores que 1 ha (`AREA_MIN_HA`), isto é, 100 pixels de 10 m.
- Ao vetorizar, polígonos abaixo de 1 ha são descartados de novo, com área calculada em CRS métrico.

Motivo do 1 ha: a base de vegetação tem pixel de 30 m e as imagens, 10 m. A diferença de resolução cria faixas de borda que seriam lidas como perda. Perdas menores que 1 ha ficam fora do radar. Isso é uma escolha de projeto: [[NUMERO: hectares de perda abaixo de 1 ha que ficaram de fora, se medido]].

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

**Divisão em xadrez.** A área é dividida em blocos quadrados de 5 km de lado, alternados como um tabuleiro: os "brancos" servem para escolher os limiares (calibração) e os "pretos" para medir o acerto (teste) (`mascara_xadrez`). O objetivo é não medir o acerto com os mesmos dados usados para ajustar o método, o que inflaria o resultado. Blocos vizinhos são parecidos, então a separação não é perfeita; blocos de 5 km reduzem essa vizinhança [[CONFERIR: se o tamanho de bloco foi alterado no código final]].

**Calibração.** Testa-se uma grade de limiares (queda de NDVI: 0,15 a 0,40; NDVI final: 0,40 a 0,65) e escolhe-se a combinação de maior F1 só na metade de calibração (`escolher_limiares`). F1 é a média harmônica entre precisão e revocação.

**Referência.** PRODES do ano correspondente (`prodes_ano` na configuração), rasterizado na grade de 10 m (`rasterizar_referencia`).

**Métricas por área** (`metricas`), em pixels de 10 m:
- **Precisão:** da área que o radar marcou, quanto o PRODES também marca. Baixa precisão significa muito alarme falso.
- **Revocação:** da área que o PRODES marca, quanto o radar encontrou. Baixa revocação significa muita perda não detectada.
- **F1:** resumo das duas.

Valores a preencher, sempre os da metade de teste: [[NUMERO: precisão no teste]], [[NUMERO: revocação no teste]], [[NUMERO: F1 no teste]], [[NUMERO: ha previsto, ha de referência e ha de acerto]]. Os valores da metade de calibração também são reportados, para mostrar a diferença entre eles e os de teste.

**Amostra de pontos conferidos por imagem.** Além da medida por área, um conjunto de pontos é conferido visualmente em imagem de satélite, para estimar a acurácia do radar também onde o PRODES não cobre. Este procedimento ainda não está implementado no código. [[NUMERO: tamanho da amostra]] [[NUMERO: acerto nos pontos, com intervalo de confiança]] [[CONFERIR: protocolo de amostragem e quem confere]]

**Generalização.** O método é aplicado em Santa Maria de Jetibá com os limiares escolhidos em Lagoa do Mato, sem recalibrar, e o resultado é reportado separado. [[NUMERO: acurácia no ES]] [[CONFERIR: se o PRODES cobre o ES; ver limitação abaixo]]

## 11. O que a acurácia significa e não significa

O número reportado é a concordância com o PRODES, não a "verdade". Em particular:

- O PRODES mapeia corte raso em vegetação primária e tem área mínima própria. Perdas menores, degradação e vegetação secundária ficam fora da referência e contam como falso positivo, mesmo quando o radar acertou (aviso gravado no relatório, `acuracia.py`). A precisão medida tende, então, a ser menor que a real.
- Do mesmo modo, a revocação mede quanto do PRODES o radar achou, não quanto da perda real.
- O PRODES é um mapa produzido por interpretação de imagens, não verificação de campo. Não há verdade de campo neste protótipo.
- A concordância vale para o conjunto de teste, uma metade de uma área, e não garante o mesmo resultado em outro município ou bioma.

## 12. Limitações

1. **30 m contra 10 m.** A base de vegetação (30 m) e as imagens (10 m) têm resoluções diferentes; bordas de manchas podem gerar falsos positivos ou negativos. A área mínima de 1 ha mitiga, não elimina.
2. **Defasagem da base.** A base de vegetação é do último ano publicado e pode já estar atrás da época base; perdas entre os dois momentos podem aparecer ou não. [[CONFERIR: ano exato da coleção MapBiomas usada]]
3. **Cerrado na seca.** Em savanas e campos, a vegetação perde folhas na estiagem e o NDVI cai naturalmente. Mesmo comparando a mesma estação, seca excepcional, fogo natural ou manejo de pasto podem ser lidos como perda. Há risco de falso positivo em fisionomias abertas.
4. **Perda não é desmatamento ilegal.** O radar detecta remoção ou queda de vegetação. Não distingue desmatamento autorizado (com autorização de supressão), manejo permitido, queimada, corte de pastagem natural ou supressão irregular. Essa distinção exige cruzar com autorizações, que este protótipo não faz. [[CONFERIR: se há base pública de autorizações de supressão utilizável]]
5. **Nuvens persistentes.** Onde nenhuma cena é válida no período, o pixel fica sem dado e a perda ali não é vista. [[NUMERO: % da área sem dado]]
6. **Imóveis do CAR são declaratórios.** Limites podem estar errados, sobrepostos ou incompletos. A atribuição da perda a um imóvel herda esses erros.
7. **Um par de épocas.** Detecta mudança entre duas imagens-síntese, não a data da perda.
8. **Limiares ajustados em uma área.** Podem não servir em outro bioma sem recalibração.
9. **Dependência de serviços externos** (Earth Search, Sicar, INPE, IBGE), que podem mudar ou ficar fora do ar. O código separa a rede do cálculo para permitir testes offline.

## 13. Cuidados éticos

- Só dados abertos e gratuitos, sem conta pessoal nem aceite de termos em nome de terceiros.
- Sem nome, CPF ou telefone de proprietários. Os resultados identificam imóveis só pelo código do CAR.
- A lista é de **priorização para análise**, não de acusação. Um imóvel na lista não é infrator até apuração pelo órgão competente. Saídas e mapas devem trazer esse aviso.
- Falsos positivos têm custo para quem for fiscalizado sem motivo; por isso a acurácia é declarada com os números como vierem, inclusive os ruins, e a precisão é exibida junto com a lista.
- Código aberto sob Apache 2.0 e metodologia pública, para que o método possa ser auditado.

## 14. Reprodutibilidade

Etapas e arquivos: mosaico (`mosaico.py`), detecção (`deteccao.py`), cruzamento (`cruzamento.py`), acurácia (`acuracia.py`), mapa (`mapa.py`), comando único em `cli.py` (subcomandos: mosaico, detectar, cruzar, acuracia, mapa, executar). Parâmetros por área em `config\<area>.yaml`. Testes offline em `tests\`. Os relatórios JSON gravados em cada etapa registram período, cenas e limiares usados.

## Lista de marcadores pendentes

Números: cenas por época; pixels sem dado e cenas válidas por pixel; limiares escolhidos; perda abaixo de 1 ha descartada; resultados do cruzamento (polígonos, ha, imóveis, prioridades); precisão, revocação, F1 e hectares no teste; tamanho e acerto da amostra de pontos; acurácia no ES; % da área sem dado.

A conferir: código IBGE de Santa Maria de Jetibá; licenças e termos de cada fonte (via `docs\dados.md`); estação seca no ES; NBR na regra final; cortes de prioridade; tamanho do bloco do xadrez; protocolo da amostra de pontos; ano da coleção MapBiomas; cobertura do PRODES no ES; base de autorizações de supressão.
