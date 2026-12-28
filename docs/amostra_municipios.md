# A ponte numa amostra sorteada de municípios do Maranhão

O método abaixo foi fixado em 24/12/2026, antes de qualquer resultado. Mudança depois disso entra em "Desvios do método", com o motivo.

## Perguntas

- (a) A ponte funciona num município sorteado sem ajuste manual?
- (b) Quanto da vegetação do mapa da FBDS tem perda registrada no PRODES de 2014 a 2025, em manchas de 1 ha ou mais?
- (c) Quanto tempo e memória cada município leva?

## Método

**Universo.** Municípios do Maranhão da lista do IBGE, com pasta no repositório público da FBDS, e cujo bioma predominante (maior parte da área do município) é Cerrado ou Amazônia, os dois com PRODES tratado pelo `preparar_ponte.py`. O bioma vem dos limites de bioma publicados pelo INPE (TerraBrasilis) cruzados com a malha municipal do IBGE; o que não é Cerrado nem Amazônia conta como outro (Caatinga). Lagoa do Mato fica fora.

Conta como "com pasta" o município cuja pasta existe na FBDS mesmo que o nome seja escrito de outro jeito (hífen, apóstrofo ou nome anterior). Se o `preparar_ponte.py` não achar uma pasta que existe, é falha, não falta de dado.

**Sorteio.** Códigos IBGE do universo em ordem crescente, embaralhados por `random.Random(20261224).shuffle`. Entram os 12 primeiros. Não há troca por resultado ruim. Só se pula um município se a fonte não tiver o dado (arquivo inexistente no servidor), o que fica registrado, e então entra o seguinte da ordem.

**Configuração de cada município.** Gerada pelo script, sem edição à mão: nome e código do IBGE; bioma predominante; projeção SIRGAS 2000 / UTM do fuso do centro do município; mapa de origem FBDS, ano da imagem 2013; DETER desde 01/08/2024 (o `preparar_ponte.py` só o baixa no Cerrado).

**Execução.** As mesmas etapas de Lagoa do Mato: `preparar_ponte.py` e `inovacar ponte propor`, só com fontes oficiais (sem radar, sem Sentinel-2).

**Medida (b).** Na proposta, soma de `area_ha` (parte dentro de `VEGETACAO_ATUAL`) das manchas com fonte principal PRODES e ano até 2025, dividida pela área da vegetação do mapa. É a conta que dá 17,4 mil ha e 16,6% em Lagoa do Mato. O DETER, o PRODES 2026 e o radar não entram.

**Controle.** Antes do lote, o cálculo do script precisa reproduzir o número de Lagoa do Mato, de duas formas: sobre os dados já usados no projeto e refazendo o município do zero pelo mesmo caminho do lote. Se não bater, para.

**Falhas.** Qualquer erro em uma etapa conta como falha em (a), com a causa, e o lote segue. Se o mapa e o PRODES tiverem sido gravados antes do erro (por exemplo, só o DETER falhou), (b) ainda é medida e marcada como tal. Recusa do servidor (bloqueio) para o lote.

**Medida (c).** Tempo de parede de cada etapa e pico de memória do processo que a executa. O tempo de preparar depende da rede.

**Ensaio de `aplicar`.** Numa pasta separada, todas as manchas são marcadas como aceitas com o responsável "ENSAIO". Serve só para tempo, memória e conferência de área (hectares retirados contra hectares aceitos). Não é mapa revisado e não pode ser citado como tal.

**Sensibilidade (não substitui a medida principal).** Nos municípios em que o segundo bioma (Cerrado ou Amazônia) ocupa 1% ou mais da área, repete-se `propor` juntando o PRODES dos dois biomas, para ver quanto a configuração de um bioma só deixa de fora.

**Resumo.** Mediana, mínimo, máximo e total dos 12. Amostra pequena: não vale como medida do estado.

## Desvios do método

- O lote foi interrompido uma vez por falta de memória no notebook, durante o `preparar` do A8, e retomado. O tempo de `preparar` do A8 não inclui o download da FBDS (cerca de 13 s), que já estava em disco.
- Depois dos resultados, foi conferido o ano da imagem na legenda do mapa de cada município. Três não são de 2013 (ver abaixo). A medida principal fica como foi registrada, com 2013; a correção vem separada.
- Também vieram depois dos resultados a conferência dos zeros, o diagnóstico das falhas e o recorte por bioma.
- O script limita cada etapa a 1 hora (não estava no método). Nenhuma etapa chegou ao limite; a maior levou 52 minutos.

## Controle

Os dois passaram: 17.422,01 ha e 16,60% em Lagoa do Mato, sobre os dados já usados no projeto e refazendo o município do zero pelo caminho do lote. São 1.292 manchas nos dois.

## Resultado

Medida registrada antes (PRODES 2014 a 2025, manchas de 1 ha ou mais). Todos os hectares e percentuais são cálculo nosso sobre FBDS e PRODES.

| | Bioma | Ano da imagem do mapa | Vegetação do mapa (ha) | Perda registrada (ha) | % | Execução |
|---|---|---|---|---|---|---|
| A1 | Cerrado | 2013 | 176.462 | 33.725 | 19,11 | falha em `aplicar` |
| A2 | Cerrado | 2013 | 5.827 | 26 | 0,45 | sem falha |
| A3 | Amazônia | **2020** | 5.491 | 0 | 0,00 | sem falha |
| A4 | Amazônia | **2020** | 24.079 | 74 | 0,31 | sem falha |
| A5 | Cerrado | 2013 | 35.826 | 5.779 | 16,13 | sem falha |
| A6 | Cerrado | 2013 | 28.632 | 7.376 | 25,76 | falha em `preparar` |
| A7 | Cerrado | 2013 | 55.874 | 7.982 | 14,29 | sem falha |
| A8 | Cerrado | 2013 | 146.574 | 13.565 | 9,25 | sem falha |
| A9 | Cerrado | 2013 | 106.272 | 10.659 | 10,03 | sem falha |
| A10 | Cerrado | 2013 | 20.700 | 2.159 | 10,43 | sem falha |
| A11 | Cerrado | 2013 | 40.309 | 2.053 | 5,09 | sem falha |
| A12 | Amazônia | **2020** | 25.946 | 0 | 0,00 | sem falha |

| Recorte | Municípios | Mediana | Mínimo | Máximo | Perda total (ha) | Vegetação total (ha) | Total / total |
|---|---|---|---|---|---|---|---|
| Registrado | 12 | 9,64% | 0,00% | 25,76% | 83.398 | 671.992 | 12,41% |
| Só mapas de 2013 (posterior) | 9 | 10,43% | 0,45% | 25,76% | 83.324 | 616.476 | 13,52% |

No A4, contando a partir de 2021 (ano seguinte ao do mapa), a perda cai de 74 para 60 ha (0,31% para 0,25%). A3 e A12 continuam em zero. Com essa correção a mediana dos 12 não muda.

Sensibilidade dos dois biomas: só o A4 tem 1% ou mais no segundo bioma. Juntando os dois PRODES, vai de 0,31% para 1,27% (de 0,25% para 1,06% a partir de 2021). O segundo bioma ocupa 24% da área dele.

Lagoa do Mato (16,6%) fica acima de 10 dos 12.

## Execução na versão 1.1.0: 10 sem falha, 2 com falha

As tabelas acima e esta seção são da versão 1.1.0. O que mudou na 1.1.1 está em "Depois das correções".

**A1, `aplicar` (ensaio):** "Checagem falhou, nenhuma versão foi criada: hectares não conservados (2.6e-05)", depois de cerca de 27 minutos. A área fecha; a checagem é que acusou. Em 16.641 feições tocadas, a sobra de 0,82 ha vem de uma só feição (227,6 ha) e aparece apenas quando as bordas são subdivididas a cada 0,001 grau (`DENSIFICAR_GRAUS`, em `ponte_versoes.py`). Sem subdividir, ou com 0,0001 grau, a sobra é zero. O limite é 0,001% do retirado.

**A6, `preparar` (DETER):** `GEOSException: Overlay input is mixed-dimension`. Um alerta do DETER tem geometria inválida, e `shapely.make_valid` lança erro nele (shapely 2.2.0, GEOS 3.14.1). Com `method="structure"` o mesmo alerta é lido (5,29 ha). O `deter.gpkg` não foi gravado; mapa e PRODES já estavam, então `propor` rodou sem DETER e a medida (b) vale.

## Três mapas são de 2020, não de 2013

A legenda dos mapas de uso da FBDS diz "Imagens Rapideye - Ano 2013" em 9 municípios (em um deles, lida no mosaico, porque não foi baixado o mapa de uso) e "Imagens Planet - Ano 2020" nos 3 de Amazônia. No A4, o `.shp.xml` foi criado em 31/10/2022, o que é compatível. A ferramenta não descobre esse ano: ele vem do YAML, e nada confere. Com o ano errado, ela propõe perda anterior ao mapa.

## Os zeros de Amazônia

O PRODES Amazônia registra o primeiro corte de floresta; o que já foi marcado não volta a ser registrado. A máscara de desmatamento até 2007 cobre 90% da vegetação do mapa no A3, 63% no A12 e 51% no A4. No A12, outros 33% da vegetação estão na máscara de "não floresta", que o PRODES Amazônia não monitora (no A3, 2%). No A3 e no A12 não há nenhum polígono anual de 2014 em diante. **Zero aqui não quer dizer que não houve perda de vegetação**: quer dizer que essa fonte não a registraria.

## Tempo e memória

Notebook com 10 GB de RAM, um município por vez, com outros programas abertos.

| | `preparar` (s) | pico (MB) | `propor` (s) | pico (MB) | ensaio de `aplicar` (s) | pico (MB) |
|---|---|---|---|---|---|---|
| A1 | 119 | 1.758 | 84 | 699 | falhou (cerca de 1.610) | não medido |
| A2 | 13 | 279 | 2 | 208 | 4 | 231 |
| A3 | 8 | 188 | 0 | 179 | sem manchas | |
| A4 | 11 | 339 | 1 | 195 | 5 | 222 |
| A5 | 19 | 387 | 8 | 227 | 55 | 419 |
| A6 | 22 | não medido | 13 | 252 | 82 | 353 |
| A7 | 21 | 464 | 7 | 227 | 127 | 319 |
| A8 | 107 | 2.354 | 43 | 594 | 3.110 | 828 |
| A9 | 63 | 484 | 7 | 234 | 44 | 505 |
| A10 | 57 | 440 | 4 | 232 | 19 | 274 |
| A11 | 73 | 539 | 14 | 352 | 39 | 410 |
| A12 | 46 | 209 | 1 | 194 | sem manchas | |
| Mediana | 34 | 440 (11) | 7 | 230 | 44 (9) | 353 (9) |
| Mínimo | 8 | 188 | 0 | 179 | 4 | 222 |
| Máximo | 119 | 2.354 | 84 | 699 | 3.110 | 828 |
| Total | 559 | | 184 | | 3.485 (9) | |

A mediana do `aplicar` não inclui o A1, que foi lento. No diagnóstico dele, só o cálculo (`_calcular`) levou 1.178 s. O `aplicar` do ensaio aceita todas as manchas; numa revisão real podem ser menos.

Conferência de área nos 9 ensaios concluídos: a diferença entre hectares retirados e aceitos ficou entre -0,0004% e 0,0000%. Os ensaios não são mapas revisados.

## Depois das correções (versão 1.1.1)

As causas foram corrigidas, e os municípios, refeitos no mesmo dia. **Os 12 rodam sem falha.** Os percentuais de perda não mudaram.

- **A1:** a biblioteca que subdivide as bordas (GEOS) "conserta" o polígono por conta própria quando as partes se encostam, e perdia área na medida. O mapa estava certo; a medida, não. Agora ela é feita anel por anel. A tolerância da checagem não mudou.
- **A6:** a parte degenerada do alerta é descartada, e o DETER entra. A proposta passou de 7.679 para 7.928 ha; a perda do PRODES é a mesma.
- **Tempo:** um só polígono antropizado de A1 tem 737 mil vértices, e era processado inteiro a cada mancha. Agora é recortado em volta delas.

| Ensaio de `aplicar` | A1 | A2 | A4 | A5 | A6 | A7 | A8 | A9 | A10 | A11 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1.1.0 (s) | falhou | 7 | 9 | 58 | 85 | 131 | 3.114 | 47 | 22 | 42 |
| 1.1.1 (s) | 199 | 6 | 6 | 30 | 26 | 24 | 124 | 39 | 11 | 29 |

Tempo total do comando, uma medida por município. A3 e A12 não têm manchas. O pico de memória do A1 foi de 1.131 MB.

**Mesmo mapa.** Em A5, A7, A8, A9 e A11, a versão gerada pela 1.1.1 foi comparada com a da 1.1.0: a vegetação é idêntica, e a área antropizada difere só no arredondamento (menos de 1e-14 da área).

**Validador da Dataprev.** Nos dez municípios com manchas, as duas camadas passam. O conjunto reprova na regra 2.1, porque a base é parcial (faltam camadas que só o estado tem).

## Outros achados

Os três primeiros foram corrigidos na 1.1.1.


- O `preparar_ponte.py` monta errado o nome da pasta da FBDS em 5 dos 217 municípios (4 com hífen ou apóstrofo, 1 com nome anterior). Exemplo: `.../MA/APICUM-ACU/USO/...` dá 404; `.../MA/APICUM_ACU/USO/...` dá 200. Nenhum caiu na amostra.
- No A2, o aviso "Lacuna: sem PRODES de 2014 a 2017" aparece porque não há polígono nesses anos no retângulo, não porque faltem dados.
- Pela leitura do código, o `preparar_ponte.py` para com erro se o DETER não tiver nenhum alerta no retângulo. Não ocorreu na amostra.
- O `preparar_ponte.py` não baixa o DETER da Amazônia.

## Limites

- Em 2 dos 12 municípios, o mapa da FBDS cobre só 75% e 83% do limite atual do IBGE (conferido em 28/12/2026). A perda e a porcentagem valem para a parte mapeada.

- Amostra de 12 entre 216. Não vale como medida do Maranhão.
- O PRODES não retira área onde a vegetação voltou, e nenhum resultado foi conferido em imagem.
- Os biomas não são comparáveis entre si nesta medida (ver os zeros). A área mínima mapeada pelo PRODES Amazônia é maior que a do Cerrado; isso é conhecimento geral sobre o programa, não conferido aqui.
- Os nomes ficam em `saidas\amostra_ma\resumo.csv`. Como a semente é pública, a troca por A1 a A12 não os esconde de quem refizer o sorteio.

## Como refazer

    python scripts\lote_ponte.py --sortear
    python scripts\lote_ponte.py --controle
    python scripts\lote_ponte.py

Retoma de onde parou e continua quando um município falha. `--refazer-falhas` tenta de novo só os que falharam. O script usa 2013 como ano da imagem em todos; a correção do A4 foi `inovacar ponte propor --desde 2021` em pasta separada.

## Fontes

Acesso em 24/12/2026, sem conta. Baixados cerca de 0,7 GB, em `dados\amostra_ma\`.

| Fonte | O que foi usado | Termos |
|---|---|---|
| IBGE, APIs de localidades e de malhas | lista e malha dos municípios do MA | ver `docs\dados.md` |
| INPE TerraBrasilis, WFS | limites de bioma, PRODES Cerrado e Amazônia, máscaras, DETER Cerrado | CC BY-SA 4.0 |
| FBDS, `geo.fbds.org.br/MA/` | uso do solo (shapefile) e legenda dos mapas (JPG) | "Restrições Legais: Irrestrito"; sem licença nomeada |
