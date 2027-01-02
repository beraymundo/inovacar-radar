# A ponte no Maranhão inteiro

A ponte rodou nos **217 municípios do Maranhão**, um a um, em quatro rodadas de 26 a 28/12/2026. Os números abaixo são da quarta, feita com o programa corrigido (ver "O que falhou e foi corrigido"). O documento traz também o **Tocantins** (139 municípios), **Goiás** (246), o **Piauí** (223), **Mato Grosso do Sul** (77) e uma amostra do **Pampa** (10, no Rio Grande do Sul), os limites e como repetir.

**Não é um mapa revisado.** A etapa `aplicar` aceitou todas as manchas, como ensaio, só para medir se funciona, quanto tempo leva e quantos hectares mudariam.

**Conferência de 28/12/2026.** Achamos um defeito no cálculo da área de vegetação: num município de Goiás, ela saiu 3,8% maior que a do mapa. Corrigimos o programa e refizemos o Maranhão e o Tocantins inteiros. A perda registrada não mudou em nenhum dos 356 municípios. A vegetação mudou em um só, do Maranhão: 5,55 ha a menos em 55.879 ha.

## Resultado

| | |
|---|---|
| Municípios | 217 de 217 (4 pararam porque o servidor do INPE falhou e foram refeitos em seguida, num notebook) |
| Tempo de relógio | 2 h 29 min, com downloads e pausas (as anteriores levaram de 2 h 20 min a 2 h 44 min) |
| Computador | servidor gratuito do GitHub: 4 núcleos, 16 GB, 3 cálculos ao mesmo tempo |
| Maior pico de memória de um processo | 3,1 GB |
| `propor` + `aplicar`, por município | mediana de 7 s (10 s entre os 179 com alguma mancha); máximo de 6 min 54 s |
| Manchas propostas (PRODES, inclusive o preliminar de 2026, e DETER) | 197.413, somando 1,93 milhão de ha |
| Área aceita x área retirada do mapa | diferença de no máximo 0,0014% em cada município |
| Mapas com imagens de 2013 / de 2020 | 105 / 112 |

**Perda registrada:** a parte da vegetação do mapa que tem registro no PRODES consolidado, do ano seguinte ao do mapa até 2025, em manchas de 1 ha ou mais. É cálculo nosso sobre dados da FBDS e do INPE.

| Recorte | Municípios | 1º quartil | Mediana | 3º quartil | Máximo | Perda (ha) | Vegetação do mapa (ha) |
|---|---|---|---|---|---|---|---|
| Todos | 217 | 0,14% | 2,20% | 11,30% | 29,27% | 1.743.067 | 19.420.855 |
| Cerrado | 124 | 4,42% | 10,33% | 16,66% | 29,27% | 1.689.517 | 13.939.343 |
| Amazônia | 93 | 0,00% | 0,12% | 0,60% | 4,64% | 53.550 | 5.481.512 |

Em 38 municípios não houve nenhuma mancha a propor. O bioma é o que ocupa a maior parte de cada município.

### O que falhou e foi corrigido

Na primeira rodada, 215 municípios terminaram e 2 falharam:

- **Um município mudou de nome**, e o site da FBDS guarda o mapa com o nome antigo. O YAML agora aceita `pasta_fbds`.
- **Um município foi barrado pela checagem de área do `aplicar`.** A biblioteca geométrica devolvia inteira uma feição de 0,4 ha que as manchas cobriam por completo. Nada errado foi gravado. A conta agora é refeita por outro caminho quando não fecha.

Na segunda rodada, os 217 terminaram sem falha, já com o DETER da Amazônia.

**Erro publicado nas versões 1.3.0 e 1.3.1: o ano de 14 mapas.** O programa os tratou como de 2013, mas a legenda diz 2020. São mapas de Cerrado refeitos em março de 2023, um sinal do metadado que a regra ignorava. Ela tinha sido conferida em só 17 mapas. Com o ano errado, a conta incluía perda anterior ao mapa.

- Nesses 14, a perda registrada era de 104.925 ha; o valor corrigido é 56.400 ha.
- No estado, o total passou de 1.791.593 para 1.743.067 ha, e a mediana, de 3,12% para 2,20%. O máximo não mudou.
- Agora a legenda dos **217 mapas** foi lida, uma a uma, e todas batem com o ano usado.
- Os outros 203 municípios deram a mesma perda registrada nas duas rodadas.

**Área retirada diferente da aceita, corrigida na 1.4.1.** Num município, o `aplicar` retirou 0,61 ha a mais que os 10.081,84 ha aceitos: ao consertar o contorno de uma mancha, o programa preenchia um furo dela. Na quarta rodada, com a correção, essa sobra não aparece mais. A maior diferença para menos, de 0,21 ha em cerca de 44 mil, vem da medida em duas projeções, não do corte. A perda registrada não usa essa etapa e não muda.

### Conferência com o que já tinha rodado no notebook

Dos 17 municípios medidos antes, 14 deram os mesmos números. Em dois, a perda registrada é a mesma, e apareceu um alerta novo entre as propostas. No outro, a primeira medida tinha usado o ano de 2013 para um mapa de 2020; o valor corrigido, publicado em `docs/amostra_municipios.md`, é igual ao do estado.

### Repetição em outro computador

Em 30/12/2026, o estado foi refeito do zero, com downloads novos, num computador com Windows 11, processador i9-13900K e 32 GB de memória.

- **Resultado:** 216 dos 217 municípios deram os mesmos números do servidor do GitHub: vegetação, perda registrada, manchas, área aceita e área retirada. No outro, só a área retirada mudou, em 0,01 ha de 42.507,73 ha. Foram comparados os números, não os contornos.
- **Tempo:** 3 h 58 min, com 6 cálculos ao mesmo tempo. O maior pico de memória de um processo foi de 3,0 GB.
- **Falhas:** dois municípios pararam e foram refeitos em 3 min 27 s. Num, o servidor do INPE não respondeu. No outro, a conferência recusou uma conta certa, por um defeito da biblioteca geométrica que não tinha aparecido no servidor. Nada errado foi gravado, e os dois foram refeitos com a correção.

A repetição mostra que o programa dá o mesmo resultado em outra máquina. Não confere o método nem as manchas em campo.

### Limites

- São 217 resultados separados, não um mapa único do estado. Alerta cortado por divisa perde os pedaços menores que 1 ha (`docs/regiao_contigua.md`).
- Nenhuma mancha foi conferida em imagem, e o tempo de revisão de uma analista não foi medido.
- Na Amazônia o PRODES só registra o primeiro corte de floresta: zero não quer dizer que não houve perda. E 112 mapas são de 2020, com menos anos de perda acumulada. Por isso Cerrado e Amazônia não se comparam.
- Em 51 municípios (11 de Cerrado e 40 da Amazônia), o INPE não tinha alerta do DETER na área e no período consultados. Isso não muda a perda registrada, que usa só o PRODES consolidado.
- O PRODES não informa se houve autorização nem se a vegetação voltou.
- Em 8 municípios, mais de 1% da área está fora do Cerrado e da Amazônia. A perda nessa parte não é medida, e a vegetação dela entra na conta da porcentagem.
- O validador da Dataprev aprovou as duas camadas nos 217 municípios (ver [abaixo](#validador-da-dataprev)).

## Tocantins: 139 municípios

Em 27/12/2026 a ponte rodou nos **139 municípios do Tocantins**, também como **ensaio**, sem revisão humana. São 139 resultados separados.

| | |
|---|---|
| Municípios | 139 de 139 |
| Tempo de relógio | 2 h 4 min no servidor do GitHub (rodada de 28/12), para 135 deles; os outros 4 rodaram depois, num notebook |
| `propor` + `aplicar`, por município | mediana de 14 s; máximo de 10 min 36 s |
| Maior pico de memória de um processo | 3,3 GB |
| Manchas propostas | 98.023, somando 1,61 milhão de ha |
| Área aceita x área retirada do mapa | diferença de no máximo 0,0007% em cada município |
| Mapas com imagens de 2013 / de 2020 | 98 / 41 (legenda lida nos 139) |

| Recorte | Municípios | 1º quartil | Mediana | 3º quartil | Máximo | Perda (ha) | Vegetação do mapa (ha) |
|---|---|---|---|---|---|---|---|
| Todos | 139 | 2,43% | 8,91% | 13,09% | 23,95% | 1.454.711 | 16.915.406 |
| Cerrado | 116 | 5,82% | 10,58% | 13,93% | 23,95% | 1.452.082 | 16.163.048 |
| Amazônia | 23 | 0,10% | 0,23% | 0,51% | 1,41% | 2.629 | 752.359 |

Na primeira rodada, de 27/12, três não rodaram:

- **Um foi barrado pela checagem do `aplicar`.** Em um recorte, a biblioteca geométrica (GEOS 3.14.1) devolvia um pedaço de 0,49 ha fora da mancha aceita. Nada foi gravado. A 1.4.1 refaz a conta por outro caminho.
- **Um tinha um arquivo do mapa com a extensão em maiúsculas** no site da FBDS. A 1.4.1 aceita.
- **Um não tinha o ano legível no metadado.** A legenda diz 2013, e o ano foi informado à mão.

Os limites são os mesmos do Maranhão. Em 7 municípios (1 de Cerrado e 6 da Amazônia), o INPE não tinha alerta do DETER na área e no período consultados.

## Goiás: 246 municípios

Em 28/12/2026 a ponte rodou em **242 dos 246 municípios de Goiás**, também como **ensaio**, sem revisão humana. São 242 resultados separados. Os outros 4 são de Mata Atlântica na maior parte e ficaram de fora porque, naquela data, o programa só aceitava Cerrado e Amazônia. Eles rodaram em 01/01/2027, em outro computador, sem falha. São menos de 10, e por isso a tabela abaixo continua só com os 242 de Cerrado.

| | |
|---|---|
| Municípios | 242 de 242 (2 pararam porque o servidor do INPE falhou e foram refeitos num notebook) |
| Tempo de relógio | 3 h 21 min no servidor do GitHub |
| `propor` + `aplicar`, por município | mediana de 8 s; máximo de 8 min 9 s |
| Maior pico de memória de um processo | 3,8 GB |
| Manchas propostas | 66.356, somando 0,55 milhão de ha |
| Área aceita x área retirada do mapa | diferença de no máximo 0,002% em cada município |
| Mapas com imagens de 2013 | todos (legenda lida nos 246) |

| Recorte | Municípios | 1º quartil | Mediana | 3º quartil | Máximo | Perda (ha) | Vegetação do mapa (ha) |
|---|---|---|---|---|---|---|---|
| Todos (Cerrado) | 242 | 1,29% | 3,20% | 5,77% | 16,59% | 530.125 | 10.472.290 |

- **A primeira rodada de Goiás mostrou um defeito.** Num município, a área de vegetação saiu 8.580 ha em vez de 8.265 ha: o recorte rápido da biblioteca geométrica devolveu um quadrado inteiro no lugar de um pedaço. O aviso de área por mancha, criado na 1.4.2, foi o que chamou a atenção. O programa agora confere se a soma dos pedaços dá a área do mapa, e o estado foi refeito. A vegetação mudou em mais um município, em 0,11 ha.
- **Uma mancha ainda difere** em 0,12 ha dos 841,72 ha propostos. Conferimos: o mapa tem ali uma borda reta de 11,7 km, e a reta em graus não coincide com a reta em metros. É diferença de projeção, não de corte.
- Em 13 municípios, mais de 1% da área está fora do Cerrado e da Amazônia. A perda nessa parte não é medida, e a vegetação dela entra na conta da porcentagem.
- Em 62 municípios, o INPE não tinha alerta do DETER na área e no período consultados. Os demais limites são os do Maranhão.

## Piauí: 223 municípios, com a Caatinga

Em 31/12/2026 a ponte rodou em **223 dos 224 municípios do Piauí**, também como **ensaio**, sem revisão humana. São 223 resultados separados: 107 com a maior parte no Cerrado e 116 na Caatinga, que até 28/12 o programa não tratava. O que falta tem, na FBDS, um arquivo que só traz a classe água. Os 107 de Cerrado, já rodados em 28/12, deram os mesmos números.

| | |
|---|---|
| Municípios | 223 de 224 |
| Tempo de relógio | 2 h 2 min no servidor do GitHub |
| `propor` + `aplicar`, por município | mediana de 6 s; máximo de 2 min 22 s |
| Maior pico de memória de um processo | 1,6 GB |
| Manchas propostas | 71.854, somando 0,94 milhão de ha |
| Área aceita x área retirada do mapa | diferença de no máximo 0,001% em cada município |
| Mapas com imagens de 2013 / 2019 / 2021 | 40 / 169 / 14 (legenda lida nos 224) |

| Recorte | Municípios | 1º quartil | Mediana | 3º quartil | Máximo | Perda (ha) | Vegetação do mapa (ha) |
|---|---|---|---|---|---|---|---|
| Todos | 223 | 0,89% | 1,98% | 3,90% | 35,59% | 860.348 | 18.143.428 |
| Cerrado | 107 | 2,00% | 3,40% | 6,20% | 35,59% | 713.952 | 9.831.196 |
| Caatinga | 116 | 0,43% | 1,20% | 2,12% | 8,05% | 146.395 | 8.312.231 |

- **Na primeira rodada, um município foi barrado por falso alarme** e refeito num notebook, depois da correção. A conferência via uma lasca de 0,4 m² que não existe, inventada pela biblioteca geométrica. Na de 31/12, ele rodou direto.
- Em 48 municípios, outro bioma ocupa 1% ou mais da área. A tabela conta só o PRODES do bioma maior; somar o do outro acrescentaria 48.462 ha.
- Na Caatinga não há DETER aberto: a proposta usa só o PRODES.
- Os mapas são de 2013, 2019 ou 2021: os períodos somados não são iguais. Os biomas não se comparam nesta medida. Os demais limites são os do Maranhão.

## Mato Grosso do Sul: 77 municípios, com Mata Atlântica e Pantanal

A ponte rodou em **77 dos 79 municípios de Mato Grosso do Sul**, também como **ensaio**, sem revisão humana. São 77 resultados separados: 51 municípios com a maior parte no Cerrado, 23 na Mata Atlântica e 3 no Pantanal. Os outros 2 não têm mapa na FBDS. Foram 74 em 31/12/2026, no GitHub, e 3 em 01/01/2027, em outro computador, porque o site da FBDS não tinha respondido na primeira rodada.

| | |
|---|---|
| Municípios | 77 de 77 com mapa |
| Tempo de relógio, nos 74 primeiros | 1 h 37 min no servidor do GitHub |
| `propor` + `aplicar`, por município, nos 74 primeiros | mediana de 22 s; máximo de 8 min 26 s |
| Maior pico de memória de um processo, nos 74 primeiros | 5,4 GB |
| Manchas propostas | 20.273, somando 0,41 milhão de ha |
| Área aceita x área retirada do mapa | diferença de no máximo 0,0008% em cada município |
| Mapas com imagens de 2013 | todos os 77 (legenda lida em cada um) |

| Recorte | Municípios | 1º quartil | Mediana | 3º quartil | Máximo | Perda (ha) | Vegetação do mapa (ha) |
|---|---|---|---|---|---|---|---|
| Todos | 77 | 0,62% | 2,84% | 5,16% | 11,90% | 389.190 | 8.225.883 |
| Cerrado | 51 | 1,65% | 4,37% | 5,63% | 11,90% | - | - |
| Mata Atlântica | 23 | 0,27% | 0,51% | 0,92% | 5,74% | - | - |

- O Pantanal tem só 3 municípios rodados, e recorte com menos de 10 não é mostrado. Os hectares dos outros dois também não, porque a conta de subtração daria o valor dele.
- **O que foi testado é a ponte, não o radar.** Os limiares do radar foram ajustados no Cerrado e não valem para esses biomas.
- Em 28 dos 74 primeiros municípios a proposta saiu sem DETER, quase todos na Mata Atlântica e no Pantanal: no servidor aberto do INPE (TerraBrasilis), consultado em 31/12/2026, só há camada do DETER para o Cerrado e para a Amazônia.
- Em 30 municípios, outro bioma ocupa 1% ou mais da área. A tabela conta só o PRODES do bioma maior; somar o do outro acrescentaria 64.690 ha.
- Os biomas não se comparam nesta medida, e não conferimos ainda se os mapas daqui cobrem o município inteiro. Os demais limites são os do Maranhão.

## Pampa: 10 municípios do Rio Grande do Sul, sorteados

Em 01/01/2027 a ponte rodou em **10 municípios do Pampa**, também como **ensaio**, sem revisão humana. Com eles, ela passou pelos seis biomas do PRODES. Não é o estado inteiro: são 10 sorteados, com semente fixa, entre os 71 municípios do Rio Grande do Sul em que o Pampa predomina e que têm mapa na FBDS. Nenhum foi trocado, e os 10 rodaram.

| Recorte | Municípios | 1º quartil | Mediana | 3º quartil | Máximo | Perda (ha) | Vegetação do mapa (ha) |
|---|---|---|---|---|---|---|---|
| Pampa, sorteados | 10 | 0,01% | 0,27% | 0,83% | 1,20% | 403 | 64.059 |

- **Mostra que o programa roda ali, não que a medida serve para o Pampa.** Dos 160 municípios gaúchos em que o Pampa predomina, 89 não têm mapa na FBDS e não entraram no sorteio. Vários dos sorteados ficam na borda com a Mata Atlântica.
- Três municípios não tiveram nenhuma mancha a propor. Todos os mapas são de 2013, pela legenda.
- Não há DETER aberto para o Pampa. Somar o PRODES da Mata Atlântica nos municípios de borda acrescentaria 445 ha, mais do que a perda contada na tabela.

## Tamanho da fila de revisão no Maranhão

A máquina termina em horas; a revisão é que pesa. Medido em 31/12/2026 nas propostas do ensaio, com `scripts/tamanho_fila.py`:

| | Manchas | Área (ha) |
|---|---|---|
| Todas, em 179 municípios (nos outros 38 não há proposta) | 197.413 | 1.932.715 |
| Com aviso de perda antiga: uma a uma, fora do aceite em lote | 153.636 (78%) | 1.569.655 |
| Sem esse aviso: podem ir no aceite em lote | 43.777 (22%) | 363.060 |

A área é concentrada: as **4.016 maiores manchas (2%) somam metade da área**, as 39.143 maiores (20%) somam 80%, e as 84.576 maiores (43%), 90%.

**Horas de revisão: hipótese, não medida.** O tempo de uma analista ainda não foi medido, e isto só mostra a ordem de grandeza:

| Tempo por mancha (hipótese) | As que somam metade da área | As que somam 80% | Todas |
|---|---|---|---|
| 1 minuto | 67 h | 652 h | 3.290 h |
| 3 minutos | 201 h | 1.957 h | 9.871 h |
| 5 minutos | 335 h | 3.262 h | 16.451 h |

Essa é a fila acumulada desde a data de cada mapa, de 2013 ou de 2020. Depois da primeira atualização, entra só o que for registrado de novo; não medimos quanto é por ano. As outras quatro filas estaduais não foram medidas.

## Mapas que não cobrem o município inteiro

Em 28/12/2026 comparamos os mapas da FBDS dos 705 municípios rodados até então, em quatro estados, com o limite atual do IBGE. Em **21 deles** (15 do Maranhão, 5 do Piauí e 1 do Tocantins), o mapa cobre menos de 95% do limite; no pior caso, 36%. Não verificamos o motivo; uma hipótese é a mudança de divisas depois do mapa.

Nesses municípios, a perda registrada e a porcentagem valem só para a parte mapeada. O programa agora avisa quando isso acontece.

A triagem olhou a extensão de cada mapa e mediu a área onde a folga passava de 1 km. Um buraco no meio de um mapa não apareceria nela.

## Validador da Dataprev

No Maranhão, o validador rodou nos 217 municípios em 31/12/2026, em outro computador. As duas camadas passam em todos: nos 217 mapas de partida e nas 179 versões geradas (os outros 38 não têm mancha proposta, então não há versão nova). Detalhes em [exatidao_estado.md](exatidao_estado.md).

Fora do Maranhão, ele rodou em 11 municípios, em 30/12/2026: 4 de Goiás, 4 do Tocantins e 3 do Piauí. Também passam, no mapa de partida e na versão gerada. Não é sorteio: são os que foram refeitos no notebook, quase todos porque a ponte tinha parado neles alguma vez. Em 01/01/2027 rodou em mais 17: os 10 sorteados do Pampa, os 4 de Mata Atlântica de Goiás e os 3 últimos de Mato Grosso do Sul. As duas camadas passam nos 17 mapas de partida e nas 13 versões geradas (os outros 4 não têm mancha proposta). São 28 municípios fora do Maranhão; nos demais ele não rodou.

Em todos, o conjunto completo reprova na regra 2.1, porque a base é parcial. O validador confere o formato do arquivo, não se o mapa está certo.

## Outro estado

A opção `--uf` roda o mesmo lote em outro estado com mapa na FBDS (`--uf TO`, por exemplo); o padrão é `MA`. As pastas passam a ser `dados/estado_<uf>` e `saidas/estado_<uf>`. No GitHub, preencha o campo `uf` do fluxo **Estado inteiro**.

- **O ano das imagens não vale de um estado para outro.** No Piauí, o padrão de metadado que no Maranhão indica 2020 aparece em mapas que a legenda data de 2021, e há mapas de 2019. Fora do Maranhão, o programa só usa o ano conferido com a legenda no próprio estado, o que está em `scripts/anos_da_legenda.csv` (lido por nós na legenda, mapa a mapa) ou o informado em `dados/estado_<uf>/anos.csv`. O município sem isso não roda: aparece como `sem_ano` na tela e no resumo, sem parar o lote.
- **Tocantins:** as legendas dos 139 mapas foram lidas em 26/12/2026. A regra, com a exceção dos mapas refeitos em março de 2023 (são de 2020), deu o ano da legenda nos 138 em que o metadado permite ler: 97 de 2013 e 41 de 2020. O que sobra é de 2013 pela legenda e está na tabela.
- **Goiás:** as legendas dos 246 mapas foram lidas em 28/12/2026, e todas dizem 2013. A regra lê o ano em 234; os outros 12 estão na tabela.
- **Piauí:** as legendas dos 224 mapas foram lidas em 28/12/2026: 40 de 2013, 170 de 2019 e 14 de 2021. Todos estão na tabela, porque a regra do Maranhão erraria 16.
- Os seis biomas do PRODES rodam desde 31/12/2026. O município entra pelo bioma que ocupa a maior parte dele, e **a proposta usa só o PRODES desse bioma**. A perda no segundo bioma é medida à parte e não entra nas tabelas: somaria 12.700 ha no Maranhão, 9.253 no Tocantins, 48.462 no Piauí e 64.690 em Mato Grosso do Sul. Ao preparar um município de divisa fora do lote, `segundo_bioma` no arquivo de configuração junta os dois.
- No GitHub não há `anos.csv`: lá, só roda o município com ano na tabela ou lido pela regra.
- Se o segredo `ESTADO_SOMENTE` estiver preenchido com códigos de outro estado, apague-o antes.

## Como repetir de graça, no GitHub

1. Faça uma cópia (fork) do repositório, abra a aba **Actions** e habilite os fluxos, se o GitHub pedir.
2. Para abrir depois o detalhe por município, crie um certificado seu, fora da pasta do projeto, e ponha o conteúdo de `publica.pem` em `.github/estado_publica.pem`. Nunca envie `chave.pem` ao GitHub.

    `openssl req -x509 -newkey rsa:3072 -nodes -days 365 -subj "/CN=estado" -keyout chave.pem -out publica.pem`

3. Em **Estado inteiro**, clique em **Run workflow** e troque o 6 por **217**.
4. O resumo, sem nomes, aparece na página da execução. Baixe o arquivo `estado-detalhe`, descompacte e abra com:

    `openssl cms -decrypt -binary -inform DER -in detalhe.tgz.cms -inkey chave.pem -out detalhe.tgz`

# Como rodar no seu computador

Este guia é para um computador com Windows.

## 1. O que o computador precisa

- Windows 10 ou 11, com internet.
- Memória: 16 GB ou mais é confortável. Com menos o programa roda, um município por vez.
- Disco: pelo menos **27 GB livres**.
- Nenhuma conta, senha ou serviço pago.

## 2. Instalar (uma vez)

1. Instale o Python **3.14** (o projeto não foi testado no 3.15). Em <https://www.python.org/downloads/windows/>, procure a versão 3.14 mais nova e clique em "Windows installer (64-bit)". Se aparecer a opção "Add python.exe to PATH", marque.
2. Baixe o projeto em <https://github.com/beraymundo/inovacar-radar>: botão "Code", depois "Download ZIP". Abra o ZIP, entre na pasta `inovacar-radar-main` e copie **o conteúdo dela** para uma pasta nova, `C:\inovacar`. Confira: o arquivo `pyproject.toml` tem de estar direto em `C:\inovacar`.
3. Abra o PowerShell (menu Iniciar, digite "PowerShell") e rode, uma linha por vez:

```
cd C:\inovacar
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
```

A última linha baixa as bibliotecas e leva alguns minutos. Se a segunda disser que o Python 3.14 não foi encontrado, a instalação do passo 1 não terminou.

## 3. Antes de rodar

Em Configurações do Windows, Sistema, Energia, coloque "Suspender" em **Nunca** (e deixe o computador na tomada; se for notebook, não feche a tampa). Pause as atualizações do Windows por um dia, para ele não reiniciar no meio.

Para ver a conta sem rodar o lote:

```
cd C:\inovacar
.venv\Scripts\python.exe scripts\lote_ponte.py --estado --so-estimar
```

Na primeira vez ele baixa a lista de municípios (cerca de 15 MB) e mostra quantos são, o tempo, o download, o disco e o espaço livre.

## 4. O comando

```
cd C:\inovacar
.venv\Scripts\python.exe scripts\lote_ponte.py --estado
```

O programa escolhe quantos municípios calcular ao mesmo tempo, pela memória livre e pelo número de núcleos (no máximo 6). Para escolher, acrescente `--processos 3`, por exemplo. Conte cerca de 2 GB de memória livre por processo, mais 3,5 GB para o download e o Windows. O download é sempre um município por vez, com pausa de 15 segundos, para não sobrecarregar os servidores públicos.

Cada município terminado mostra uma linha, com a contagem, as falhas e o tempo que falta. A cada minuto aparece o que está em andamento.

**Terminou** quando aparecer "Resumos em ..." e a janela voltar a aceitar comandos. Abra `saidas\estado_ma\resumo_publicavel.md`: "Ainda por rodar" deve ser 0. Se não for, rode o mesmo comando de novo.

## 5. Quanto esperar

Medido no servidor do GitHub (4 núcleos, 3 cálculos ao mesmo tempo): de 2 h 20 min a 2 h 44 min, em quatro rodadas. Num computador comum, depende da internet e do número de núcleos; reserve o dia.

- **Download:** cerca de 7 GB, pela estimativa. O programa para em 15 GB.
- **Disco:** cerca de 16 GB, pela estimativa. O programa exige 26 GB livres para começar.

Os arquivos grandes do ensaio são apagados quando o município termina sem falha. Com `--manter-ensaio` eles ficam, e o disco quase dobra.

## 6. Parar e retomar

- **Parar:** aperte `Ctrl+C` na janela do PowerShell e espere a mensagem "Parando...". O que estava pela metade é descartado. Se nada acontecer, aperte `Esc` e depois `Ctrl+C` de novo.
- Não clique dentro da janela enquanto o programa roda: isso pode congelar a tela. Se ela parar de mudar por mais de 2 minutos, aperte `Esc`.
- **Retomar:** abra o PowerShell e rode de novo as **duas** linhas da seção 4, começando pelo `cd C:\inovacar`. Os municípios prontos não são refeitos.
- Vale também depois de queda de energia, reinício ou janela fechada.
- Se o programa disser **o servidor recusou o pedido**, não insista na hora. Espere algumas horas e rode de novo.
- Se disser **falhas seguidas no preparo**, confira a internet e rode de novo.
- Falha de um município não para os outros. No fim, para tentar de novo só os que falharam:

```
cd C:\inovacar
.venv\Scripts\python.exe scripts\lote_ponte.py --estado --refazer-falhas --processos 1
```

## 7. O ano das imagens de cada mapa

No Maranhão, 105 mapas da FBDS são de imagens de 2013 e 112, de 2020. Com o ano errado, a ponte proporia perda anterior ao mapa. O programa infere o ano pelo arquivo de metadado que acompanha cada mapa (regra conferida com a legenda nos 217 mapas do Maranhão). Quando não consegue, usa 2013 e marca **ASSUMIDO** na tela e no resumo.

Para corrigir um município: leia o ano na legenda, em `https://geo.fbds.org.br/MA/`, na pasta do município, subpasta `MAPAS`, arquivo `USO_DO_SOLO.jpg` ou `USO.jpg`. Crie o arquivo `dados\estado_ma\anos.csv` com uma linha `código do IBGE,ano` por município e rode o comando de novo. Só esses são refeitos. No Bloco de Notas, em Salvar como, escolha "Todos os arquivos" e digite `anos.csv`. Exemplo de linha: `2105922,2013`. O código e a marca `assumido` estão em `resumo.csv`, colunas `codigo` e `ano_fonte`.

## 8. O que sai

Da pasta `saidas\estado_ma`:

| Arquivo | O que é | Pode publicar? |
|---|---|---|
| `resumo_publicavel.md` | totais, falhas por causa, distribuição da perda, tempos e memória | sim, sem nome de município |
| `resumo.csv` | uma linha por município, com nome | não |
| `falhas.csv` | as falhas, com a mensagem | não |
| `sem_mapa.csv` | municípios sem mapa disponível | não |

Não apague `dados` enquanto houver algo por refazer.
