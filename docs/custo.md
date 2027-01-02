# Custo de implantação, operação e manutenção (versão 0.1)

> Este documento cita arquivos de trabalho que não são publicados (como `numeros.md`, `plano.md`, `formulario.md`, `respostas_formulario.md`, `backlog.md`, `log.md` e a pasta `saidas`).

Escrito em 19/12/2026 e revisto em 20, 21 e 24/12/2026. O tempo vem dos arquivos `mosaico_*.json` (campo `tempo_s`) de Lagoa do Mato e Santa Maria de Jetibá e, desde 21/12, de uma quadrícula inteira medida com o notebook (Ryzen 5 5500U) sem outras rodadas. Os cenários da seção 4 usam as medições de 20/12, feitas em paralelo e com o código anterior, e por isso valem como **teto**. Nada foi medido em máquina de nuvem. Estes custos são do radar, que é opcional: a ponte, sozinha, processa um município em minutos.

Responde ao critério 5 do edital (7.10), "Viabilidade financeira": custo-benefício sustentável, clareza e razoabilidade nos custos de implantação, operação e manutenção, compatível com o orçamento público e sem custos recorrentes abusivos.

Convenção: número com fonte e data é consultado; `[ESTIMATIVA]` é suposição do projeto; `[MEDIDO]` sai de um arquivo de rodada, com o arquivo citado; "a conferir" ainda não foi checado na fonte.

## 1. Resumo para a banca

- **Licenças: R$ 0.** Python, rasterio, geopandas, numpy, folium e o próprio código (Apache 2.0) são livres. Não há cobrança por usuário, por estado nem por área.
- **Dados: R$ 0.** Sentinel-2, base de vegetação (MapBiomas Coleção 10, 2024, lida de espelho público não oficial; ESA WorldCover 2021 como teste de sensibilidade; na implantação, a base oficial do estado), PRODES, WFS do Sicar e malhas do IBGE são públicos e gratuitos.
- **Computação do radar (opcional): centenas de reais por estado por passada, não milhões (estimativa a partir de tempo medido).** Com as medições de 21/12 (fim da seção 4.1), uma passada do produto (três mosaicos) no Maranhão inteiro custaria de **R$ 190 a R$ 380** em nuvem pública (us-west-2 sob demanda), ou zero de nuvem em servidor que o estado já tem. As medições de 20/12, com o código anterior e rodadas em paralelo, davam de R$ 800 a R$ 1.300 e ficam como teto. O tempo é do notebook do projeto, e o preço, o da tabela pública.
- **O maior custo é gente:** implantar e manter uma ferramenta Python, não pagar infraestrutura.
- **Custo total anual por estado, com pessoa (`[ESTIMATIVA]`):** para um estado do porte do Maranhão, com o radar mensal e uma pessoa técnica em um quarto do tempo, cerca de **R$ 70 mil por ano** (faixa de R$ 69 mil a R$ 72 mil), dos quais cerca de 95% é a pessoa. O valor da pessoa vem da nota técnica federal de 2026 para contratação de desenvolvimento de software (seção 5). Até 30/12/2026 este documento usava uma suposição nossa, menor, que dava cerca de R$ 40 mil. Não inclui as horas das analistas na revisão, ainda não medidas.
- **Prêmio da Fase 2 (até R$ 50 mil):** desenvolvimento para um estado inteiro, amostra de pontos para medir acurácia sem depender do PRODES, e computação de um piloto. Seção 6.
- Comparação: o Briefing do Desafio 2 diz "Milhões de reais gastos na elaboração de bases de referência que podem levar mais de 2 anos para estarem prontas e disponíveis para uso no sistema" (Briefing dos Desafios, caixa "Em Números" do Desafio 2, página 9 do PDF `docs\edital\61b61be7-bdfd-4ab6-b982-3c6661319b30.pdf`, conferido em 20/12/2026).

## 2. Preços consultados

| Item | Valor | Fonte | Data |
|---|---|---|---|
| AWS EC2 m6i.xlarge (4 vCPU, 16 GiB), Linux, sob demanda, us-west-2 (Oregon) | US$ 0,192/h | ec2.shop, agregador da tabela pública de preços da AWS (`https://ec2.shop?region=us-west-2&filter=m6i.xlarge`) | 19/12/2026 |
| Mesmo, preço spot (máquina ociosa, pode ser interrompida) us-west-2 | US$ 0,0687/h | idem | 19/12/2026 |
| AWS EC2 m6i.xlarge, sob demanda, sa-east-1 (São Paulo) | US$ 0,306/h | `https://ec2.shop?region=sa-east-1&filter=m6i.xlarge` | 19/12/2026 |
| Mesmo, spot, sa-east-1 | US$ 0,1142/h | idem | 19/12/2026 |
| AWS EC2 m6i.2xlarge (8 vCPU, 32 GiB), sob demanda, us-west-2 / sa-east-1 | US$ 0,384/h / US$ 0,612/h | idem | 19/12/2026 |
| Câmbio | R$ 5,6801 por US$ | Banco Central, SGS série 10813, valor de 18/12/2026 (`https://api.bcb.gov.br/dados/serie/bcdata.sgs.10813/dados/ultimos/3?formato=json`) | consultado 19/12/2026 |
| Sentinel-2 L2A em COG | gratuito, "No AWS account required"; bucket `sentinel-cogs`, região us-west-2, mantido pela Element 84 | `https://registry.opendata.aws/sentinel-2-l2a-cogs/` | 19/12/2026 |
| Leitura do S3 por máquina na mesma região | sem cobrança de transferência | página de preços do S3, `https://aws.amazon.com/s3/pricing/` | (a conferir), não consultada hoje |
| Disco (EBS gp3) e armazenamento (S3) | centavos de dólar por GB por mês | `[ESTIMATIVA]`; conferir na página da AWS em C2 | – |

Preços de AWS servem de régua pública e verificável; não é escolha de fornecedor. O mesmo cálculo vale para qualquer nuvem ou servidor próprio, porque a ferramenta não usa serviço exclusivo de nenhuma nuvem.

Por que us-west-2: é a região onde estão as imagens; processar lá evita tráfego entre regiões. São Paulo fica como alternativa para quem exige dados no Brasil (custa cerca de 60% mais).

## 3. Fórmula

```
horas_maquina = area_processada_km2 / 1000 x H_POR_1000KM2
custo_R$      = horas_maquina x preco_hora_US$ x cambio
disco_GB      = area_processada_km2 / 1000 x GB_POR_1000KM2
```

- `H_POR_1000KM2`: horas de máquina para processar 1.000 km² do produto (três mosaicos: 2024, 2025 e 2026; depois, detecção, cruzamento e mapa, que levam segundos). Medido por mosaico em `tempo_s` e multiplicado por três (seção 4). Foi medido no notebook do projeto, não numa m6i.xlarge; ver ressalvas na seção 4.
- `area_processada_km2`: em município isolado é o retângulo em volta dele, maior que a área (Lagoa do Mato: 1.513 km² de área, retângulo de 46 x 60 km = 2.760 km², `docs\plano.md` 11.1). Em estado inteiro, processado por quadrícula do satélite, a sobra cai para perto de zero.
- `GB_POR_1000KM2`: medido em disco (seção 4, "Disco"): cerca de 0,06 GB por mosaico de 3 bandas e 0,11 GB por mosaico de 5 bandas, por 1.000 km², compactados (vira o marcador `DISCO_MUNICÍPIO` em `docs\respostas_formulario.md`).

## 4. Tempo medido e cenários

### 4.1 O que foi medido

Fonte: campo `tempo_s` e `grade` de cada `mosaico_*.json` em `saidas\`, conferidos em 20/12/2026. Área processada = largura x altura x (10 m)²: Lagoa do Mato 4.669 x 5.959 px = **2.782 km²** (o município tem 1.512,7 km², campo `area_km2` do `execucao.json`; o retângulo é 1,84 vez a área); Santa Maria de Jetibá 4.607 x 3.190 px = **1.470 km²** (município de 735 km², IBGE 19/12/2026; retângulo 2,0 vezes). Conta: horas = `tempo_s` / 3.600; horas por 1.000 km² = horas / km² x 1.000.

| Mosaico (`tempo_s`) | Cenas | Horas | Horas por 1.000 km² |
|---|---|---|---|
| Lagoa do Mato, validação, base 2024 (`saidas\lagoa_do_mato\validacao\mosaico_base.json`) | 18 | 7.406,0 s = 2,06 | 0,74 |
| Lagoa do Mato, validação, final 2025 (`mosaico_final.json`) | 23 | 9.136,9 s = 2,54 | 0,91 |
| Lagoa do Mato, atual, base 2024, 5 bandas (`atual\mosaico_base.json`) | 18 | 11.948,8 s = 3,32 | 1,19 |
| Lagoa do Mato, atual, final 2026, 5 bandas (`atual\mosaico_final.json`) | 24 | 12.106,2 s = 3,36 | 1,21 |
| Santa Maria de Jetibá, validação, base (`validacao\mosaico_base.json`) | 54 | 5.876,8 s = 1,63 | 1,11 |
| Santa Maria de Jetibá, validação, final (`mosaico_final.json`) | 57 | 5.761,4 s = 1,60 | 1,09 |
| Santa Maria de Jetibá, atual, base (`atual\mosaico_base.json`) | 54 | 6.177,8 s = 1,72 | 1,17 |

Média dos sete mosaicos: 1,06 h por 1.000 km² por mosaico (menor 0,74, maior 1,21). Há também mosaicos RGB em 20 m de Lagoa do Mato para as figuras (`atual\rgb_base.json` 4.752,9 s e `rgb_final.json` 5.374,4 s); não entram no custo do produto. A rodada de Santa Maria de Jetibá "atual" tem só o mosaico base (o final não existe na pasta; não sei se foi interrompida).

Por par de mosaicos (base + final): Lagoa do Mato validação 1,65 h por 1.000 km²; Santa Maria de Jetibá validação 2,20; Lagoa do Mato atual 2,40. **O produto** (união 2025 e 2026, contra a base de 2024) usa **três mosaicos**: em Lagoa do Mato, 7.406,0 + 9.136,9 + 12.106,2 = 28.649,1 s = 7,96 h = **2,86 h por 1.000 km²** (conta minha com os `tempo_s`; o mosaico base do produto é o da validação, de 3 bandas). Para Santa Maria de Jetibá não há produto rodado; estimativa: 3 x a média de seus três mosaicos (1,12) = 3,37 h por 1.000 km².

Ressalvas (valem para tudo que vem depois):
- Todas as rodadas rodaram **em paralelo** na mesma máquina e na mesma rede (cerca de 6,7 MB/s no total); o tempo está inflado pela concorrência e é **teto** para esse notebook, não tempo isolado.
- O notebook (Ryzen 5 5500U, cerca de 10 GB de RAM) não é uma m6i.xlarge. A leitura de COG é limitada pela rede; numa máquina na mesma região do bucket (us-west-2) provavelmente é mais rápida, mas não medi. Tratar o custo abaixo como estimativa, com o tempo medido como entrada.
- Extrapolar para estado supõe escala linear com a área, sem custo de borda, de reprojeção entre quadrículas nem limite de memória: **estimativa**.
- Etapas depois dos mosaicos (detecção, cruzamento, mapa, relatório): segundos (`execucao.json` do produto: mapa 5,0 s, relatório 0,02 s); desprezíveis.
- O custo de um estado em operação mensal talvez possa reaproveitar o mosaico base entre passadas; **não considerado** (só aumentaria a economia).

**Atualização de 21/12/2026:** os cenários abaixo usam o tempo do código anterior e ficam como teto. Com o código atual, uma quadrícula inteira (12.056 km²) levou 2 h 07 por mosaico, rodando sozinha: 0,175 h por 1.000 km², ou 0,53 h para os três mosaicos do produto (`docs\escala.md`, seção 9.5). Com os mesmos preços da seção 4.3, uma passada no Maranhão seria de cerca de 173 h de máquina. O retângulo de Lagoa do Mato, também sozinho, rendeu metade disso (3.507 s, 0,35 h por 1.000 km² por mosaico). Com a faixa entre as duas medições: Maranhão de 173 a 346 h de máquina, R$ 190 a R$ 380 por passada em us-west-2 ou R$ 300 a R$ 600 em sa-east-1; com a pessoa da seção 5 (R$ 67 mil por ano, referência federal), cerca de R$ 70 mil por ano (R$ 69 mil a R$ 72 mil). Estimativa linear. **Por município:** o retângulo de Lagoa do Mato (2.782 km²) levaria de 1,5 a 2,9 h de máquina para os três mosaicos, ou de R$ 1,59 a R$ 5,08 conforme a velocidade e a região da nuvem: cerca de **R$ 2 a R$ 5**.

### 4.2 Disco e memória (medidos)

Soma dos arquivos em 20/12/2026 (`du`): mosaicos de 3 bandas de Lagoa do Mato `validacao`: 169 + 171 MiB (2 mosaicos, 2.782 km²), ou 0,12 GB por 1.000 km² para o par, 0,06 por mosaico; mosaicos de 5 bandas (`atual`): 308 MiB cada, ou 0,11 GB por 1.000 km² por mosaico. Pasta `validacao` inteira: 352 MiB; `atual`: 695 MiB; `produto` (só saídas finais, sem mosaicos): 28 MiB (22 MiB do `mapa_anonimo.html`); Santa Maria de Jetibá `validacao` 336 MiB, `atual` 167 MiB; `dados\` de cada município, 5 a 6 MiB. Para um estado (estimativa, linear): um processo por quadrícula de cerca de 12.000 km² (109,8 km de lado) com 3 mosaicos de 5 bandas ocupa cerca de 4 GB, apagáveis ao fim da quadrícula; o estado inteiro, se todos os mosaicos fossem guardados, passaria de 100 GB (329.651 km² x 0,33 GB por 1.000 km²). Memória: picos amostrados de 0,9 a 1,9 GB (`docs\resultados.md`, sem JSON; `execucao.json` do produto registra só 337 MB no mapa).

### 4.3 Custo (estimativa a partir do tempo medido)

Cenários de horas por 1.000 km² do produto (3 mosaicos): **menor medido** 2,22 (3 x 0,74); **Lagoa do Mato produto** 2,86 (medido, seção 4.1; é o valor central); **maior medido** 3,63 (3 x 1,21). Santa Maria de Jetibá estimada, 3,37, cai entre o central e o maior. Preços e câmbio da seção 2 (19/12/2026, não reconsultados): R$ 1,0906 por hora (0,192 x 5,6801) em us-west-2 e R$ 1,7381 por hora (0,306 x 5,6801) em sa-east-1, sob demanda. Áreas do IBGE: Maranhão 329.651 km², Espírito Santo 46.074 km², Brasil 8.510.418 km².

| Área | Cenário (h por 1.000 km²) | Horas de máquina | R$ us-west-2 sob demanda | R$ sa-east-1 sob demanda |
|---|---|---|---|---|
| Lagoa do Mato (retângulo, 2.782 km²) | 2,22 / 2,86 / 3,63 | 6,2 / 8,0 / 10,1 | 6,73 / 8,68 / 11,00 | 10,73 / 13,83 / 17,53 |
| Santa Maria de Jetibá (retângulo, 1.470 km²) | 2,22 / 3,37 / 3,63 | 3,3 / 5,0 / 5,3 | 3,56 / 5,40 / 5,81 | 5,67 / 8,60 / 9,26 |
| Espírito Santo | 2,22 / 2,86 / 3,63 | 102 / 132 / 167 | 111 / 144 / 182 | 178 / 229 / 290 |
| Maranhão | 2,22 / 2,86 / 3,63 | 731 / 943 / 1.195 | 797 / 1.028 / 1.304 | 1.271 / 1.639 / 2.078 |
| Brasil, uma passada | 2,22 / 2,86 / 3,63 | 18.878 / 24.342 / 30.859 | 20.588 / 26.547 / 33.654 | 32.812 / 42.310 / 53.636 |

Contas (20/12/2026): horas = área / 1.000 x cenário; R$ = horas x preço por hora. Em municípios isolados o retângulo é maior que o município; em estado inteiro, por quadrícula, a sobra tende a zero (estimativa). Com máquinas spot (US$ 0,0687 por hora em us-west-2, R$ 0,39 por hora), o custo cai cerca de 64%, ao preço de o trabalho poder ser interrompido e retomado (Maranhão central: R$ 368). Tempo de relógio do Maranhão, central: 943 h / 4 processos = cerca de 236 h (10 dias); / 33 processos, um por quadrícula = cerca de 29 h, sem considerar o limite de rede.

Leitura: uma passada no país inteiro em São Paulo, no maior tempo medido, fica em cerca de R$ 54 mil, enquanto um mapa novo custa milhões (Briefing). Com execução mensal num estado do tamanho do Maranhão, o cenário central, com os tempos do código anterior, dá cerca de R$ 1.030 por mês (R$ 12,3 mil por ano) em us-west-2, só de computação, e fica como teto (com o código atual, de R$ 190 a R$ 380 por mês, seção 4.1); com a pessoa, ver seção 5. A estimativa subiu em relação à versão 0 (R$ 719 por passada no cenário "médio" de 2 h) porque o produto usa três mosaicos e não dois, e porque as rodadas com 5 bandas demoraram mais (1,2 h por 1.000 km² por mosaico contra 0,74 a 0,91 na validação).

## 5. Implantação, operação e manutenção

| Fase | O que entra | Custo de infraestrutura | Esforço de equipe `[ESTIMATIVA]` |
|---|---|---|---|
| Implantação num estado | instalar o pacote (ou a imagem Docker, se D6 existir), configurar a base oficial do estado e os limites por bioma, calibrar limiares com o PRODES ou dados do estado, treinar a equipe de análise para ler a fila e o mapa | zero de licença; uma máquina virtual ou servidor existente | 2 a 4 semanas de uma pessoa técnica, mais 1 a 2 dias de treinamento da equipe de análise |
| Operação | rodar mensal ou trimestralmente por quadrícula, publicar camadas e fila | seção 4 (computação) mais disco; em servidor próprio, só energia | poucas horas por rodada para conferir e publicar; automatizável |
| Manutenção | atualizar bibliotecas, ajustar a leitura quando sair nova versão da base de vegetação ou mudar a API de imagens, recalibrar limiares uma vez por ano | nenhum | alguns dias por ano de uma pessoa que programe em Python |

Os esforços acima são suposição do projeto, para dar ordem de grandeza; não entram no vídeo como número medido. Se entrarem no formulário, vão com "estimativa".

### Valor da pessoa técnica com fonte pública (31/12/2026)

| Item | Valor |
|---|---|
| Desenvolvedor de software pleno, salário de referência | R$ 11.023,35 por mês |
| Fator-k (encargos e demais custos de quem contrata) | 2,03 |
| Custo mensal em tempo integral | R$ 22.377 |
| Um quarto do tempo, por ano | R$ 67.132 |
| Computação do radar mensal (R$ 190 a R$ 380 por passada, seção 4.1) | R$ 2.280 a R$ 4.560 |
| **Total por ano** | **R$ 69 mil a R$ 72 mil** |

Fonte: [Nota Técnica SEI nº 15960/2026/MGI](https://www.gov.br/governodigital/pt-br/contratacoes-de-tic/legislacao/modelo-de-contratacao-de-servicos-de-desenvolvimento-manutencao-e-sustentacao-de-software/documentos-relacionados/sei_60048130_nota_tecnica_15960.pdf), da Secretaria de Governo Digital, quadros de salário e de fator-k, lida em 31/12/2026. A nota propõe os valores para a atualização do Anexo II da Portaria SGD/MGI nº 750/2023; não conferimos o texto final da portaria. São preços de referência para contratar uma empresa: com servidor do próprio estado, o custo é outro. O quarto do tempo continua hipótese nossa. Na mesma conta, a implantação de 2 a 4 semanas custa de R$ 10 mil a R$ 21 mil, uma vez.

### Custo total anual de um estado, com pessoa (conta anterior) (`[ESTIMATIVA]`, 19/12/2026)

Hipóteses: estado do porte do Maranhão (329.651 km²); execução mensal (12 passadas por ano) em us-west-2 sob demanda (seção 4); uma pessoa técnica que programe em Python, com custo total para o empregador (salário mais encargos) de R$ 12 mil por mês em tempo integral `[ESTIMATIVA]`, dedicando um quarto do tempo à operação e manutenção (R$ 3 mil por mês). O valor de R$ 12 mil é ordem de grandeza de profissional de TI pleno no setor público ou terceirizado, não vem de tabela consultada; (a conferir) com uma tabela salarial pública antes de citar o número exato.

| Cenário de tempo (medido, seção 4.1) | Computação por ano (12 x passada) | Pessoa por ano | Total por ano | Parte da pessoa |
|---|---|---|---|---|
| Menor medido (2,22 h por 1.000 km²) | R$ 9.570 | R$ 36.000 | R$ 45.570 | 79% |
| Central, Lagoa do Mato produto (2,86 h) | R$ 12.340 | R$ 36.000 | R$ 48.340 | 74% |
| Maior medido (3,63 h) | R$ 15.643 | R$ 36.000 | R$ 51.643 | 70% |

Contas: computação = custo da passada no Maranhão (seção 4.3: R$ 797, R$ 1.028, R$ 1.304) x 12; pessoa = R$ 3.000 x 12. Sem disco e armazenamento (centavos por GB por mês, irrelevante nesta ordem de grandeza). Em servidor que o estado já tem, a computação cai para perto de zero e o custo é quase só a pessoa. A implantação inicial soma, uma vez, 2 a 4 semanas de uma pessoa (R$ 6 mil a R$ 12 mil na mesma hipótese) mais 1 a 2 dias de treinamento. Este total, de cerca de R$ 48 mil por ano, é o teto. O valor adotado desde 31/12 é o da tabela acima, com a pessoa pela nota técnica federal: cerca de R$ 70 mil por ano.

### Horas de revisão (hipótese)

Não entram no total acima. A fila do Maranhão tem 197.413 manchas; as 4.016 maiores somam metade da área e pediriam de 67 a 335 horas, a 1 e a 5 minutos cada uma. Tabela e ressalvas em `docs/estado_inteiro.md`, seção "Tamanho da fila de revisão no Maranhão". O tempo por mancha é hipótese: medi-lo é a primeira tarefa do piloto.

## 6. Uso do prêmio da Fase 2

O edital prevê até R$ 50 mil por solução acelerada, pagos conforme presença e entregas (Manual v3, `docs\formulario.md`); o valor pode ser menor. Plano `[ESTIMATIVA]`, em ordem de prioridade, ligado às entregas de `docs\escala.md` seção 3:

| Parte | Valor | Para quê |
|---|---|---|
| Desenvolvimento | cerca de R$ 30 mil (60%) | horas do participante para processar um estado inteiro por quadrícula, execução mensal automática, publicação por serviço OGC e pacote de implantação |
| Acurácia independente | cerca de R$ 10 mil (20%) | conferência de uma amostra de pontos em imagem de alta resolução, por pessoa contratada por horas, com protocolo de amostragem estratificada; mede a acurácia sem depender do PRODES |
| Computação do piloto | cerca de R$ 5 mil (10%) | várias passadas no estado-piloto em nuvem pública (seção 4.1: de R$ 190 a R$ 380 por passada com o código atual; R$ 5 mil dão pelo menos 13 passadas, ou cerca de cinco no teto de R$ 1.030) e armazenamento |
| Piloto com a equipe estadual | cerca de R$ 5 mil (10%) | treinamento, material para a analista e deslocamento, se houver |

Se o prêmio vier menor, corta-se nesta ordem: piloto presencial, computação (usar máquina própria), acurácia independente; o desenvolvimento fica. (a conferir) tributação do prêmio para pessoa física antes de fechar os valores.

## 7. Por que não há custo recorrente abusivo

- Nenhuma licença, assinatura ou cobrança por usuário, por imóvel ou por área.
- Nenhum serviço exclusivo de nuvem: roda em qualquer máquina Linux ou Windows com Python, inclusive no data center do próprio governo.
- Saídas em formatos abertos (GeoTIFF COG, GeoPackage, CSV, HTML), lidas por QGIS e GeoServer, que o governo já usa (o Sicar publica WFS em GeoServer, `geoserver.car.gov.br`).
- Se o fornecedor da implantação sair, o estado fica com o código, os dados e a documentação.

## 8. Pendências depois da versão 1 (C2)

Feito em 20/12/2026: tempo por mosaico e por 1.000 km² a partir dos `mosaico_*.json` (seção 4.1); disco medido (4.2); custo refeito (4.3); o marcador `CUSTO_MUNICÍPIO`, o marcador `CUSTO_ESTADO`, o marcador `CUSTO_ANUAL_ESTADO` e o marcador `DISCO_MUNICÍPIO` em `docs\numeros.md` seções 7 e 8. Página do Briefing com "milhões" e "mais de 2 anos": conferida em 20/12/2026 (página 9 do PDF).

Falta:
- Rodada isolada (sem outras em paralelo), idealmente numa máquina de nuvem, para trocar o teto por tempo real; `execucao.json` com as etapas de mosaico (a etapa `mosaico` ainda não gravou nele).
- Conferir a página de preços do S3 (transferência na mesma região) e o preço de disco (EBS gp3); não reconsultados nesta rodada, disco fora do custo.
- Rodar o produto em Santa Maria de Jetibá (hoje só estimado) e medir um segundo estado de bioma diferente.
