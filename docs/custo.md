# Custo de implantação, operação e manutenção (versão 0.1)

Escrito em 2026-12-19 pelo planejador (tarefa C1 de `docs\backlog.md`; o backlog chama o arquivo de `custos.md`, o pedido do orquestrador fixou `custo.md`). Revisado no mesmo dia conforme `docs\revisao_R0.md` (item 9: custo anual por estado com pessoa e uso do prêmio da Fase 2; resumo coerente com a tabela; base MapBiomas); versão anterior em `docs\copias\custo_2026-12-19_antes_R0.md`. Versão 0 = estimativa sem tempo medido; a versão 1 (C2) troca os cenários pelo tempo medido em `execucao.json` (D2) nas rodadas E2 e E5.

Responde ao critério 5 do edital (7.10), "Viabilidade financeira": custo-benefício sustentável, clareza e razoabilidade nos custos de implantação, operação e manutenção, compatível com o orçamento público e sem custos recorrentes abusivos.

Convenção: número com fonte e data é consultado; `[ESTIMATIVA]` é suposição do planejador; `[MEDIR]` sai de uma rodada; `[CONFERIR]` precisa de checagem antes de ir para o vídeo ou o formulário.

## 1. Resumo para a banca

- **Licenças: R$ 0.** Python, rasterio, geopandas, numpy, folium e o próprio código (Apache 2.0) são livres. Não há cobrança por usuário, por estado nem por área.
- **Dados: R$ 0.** Sentinel-2, base de vegetação (MapBiomas Coleção 10, 2024, lida de espelho público não oficial; ESA WorldCover 2021 como teste de sensibilidade; na implantação, a base oficial do estado), PRODES, WFS do Sicar e malhas do IBGE são públicos e gratuitos.
- **Computação: de centenas a poucos milhares de reais por estado por passada, não milhões.** Nos cenários da seção 4, processar o Maranhão inteiro custa de R$ 180 a R$ 5.730 em nuvem pública, conforme o tempo que vier medido; o país inteiro, de R$ 4,6 mil a R$ 148 mil por passada. Ou zero de nuvem, em servidor que o estado já tem.
- **O maior custo é gente:** implantar e manter uma ferramenta Python, não pagar infraestrutura.
- **Custo total anual por estado, com pessoa (`[ESTIMATIVA]`):** para um estado do porte do Maranhão, com execução mensal e uma pessoa técnica em um quarto do tempo, cerca de **R$ 45 mil por ano** no cenário médio (faixa de R$ 38 mil a R$ 79 mil conforme o tempo medido), dos quais cerca de 80% é a pessoa. Conta na seção 5.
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
| Leitura do S3 por máquina na mesma região | sem cobrança de transferência | página de preços do S3, `https://aws.amazon.com/s3/pricing/` | `[CONFERIR]`, não consultada hoje |
| Disco (EBS gp3) e armazenamento (S3) | centavos de dólar por GB por mês | `[ESTIMATIVA]`; conferir na página da AWS em C2 | – |

Preços de AWS servem de régua pública e verificável; não é escolha de fornecedor. O mesmo cálculo vale para qualquer nuvem ou servidor próprio, porque a ferramenta não usa serviço exclusivo de nenhuma nuvem.

Por que us-west-2: é a região onde estão as imagens; processar lá evita tráfego entre regiões. São Paulo fica como alternativa para quem exige dados no Brasil (custa cerca de 60% mais).

## 3. Fórmula

```
horas_maquina = area_processada_km2 / 1000 x H_POR_1000KM2
custo_R$      = horas_maquina x preco_hora_US$ x cambio
disco_GB      = area_processada_km2 / 1000 x GB_POR_1000KM2
```

- `H_POR_1000KM2`: horas de uma m6i.xlarge para processar 1.000 km² (duas épocas, mosaico, detecção, cruzamento, mapa). `[MEDIR]` em E2 e E5 via `execucao.json`; o notebook do projeto (Ryzen 5 5500U) serve de referência inferior.
- `area_processada_km2`: em município isolado é o retângulo em volta dele, maior que a área (Lagoa do Mato: 1.513 km² de área, retângulo de 46 x 60 km = 2.760 km², `docs\plano.md` 11.1). Em estado inteiro, processado por quadrícula do satélite, a sobra cai para perto de zero.
- `GB_POR_1000KM2`: `[MEDIR]` (vira `[DISCO_MUNICÍPIO]` em `docs\respostas_formulario.md`). Cálculo de ordem de grandeza em `docs\plano.md` seção 7: uma banda em 10 m ocupa cerca de 40 MB por 1.000 km².

## 4. Cenários (até haver medição)

Três hipóteses de tempo, sem nenhum valor medido: rápido (0,5 h por 1.000 km²), médio (2 h) e lento (10 h). Áreas do IBGE (API de malhas v3, consultada em 19/12/2026): Maranhão 329.651 km², Espírito Santo 46.074 km², Brasil 8.510.418 km².

| Área | Cenário | Horas de máquina | R$ us-west-2 sob demanda | R$ sa-east-1 sob demanda |
|---|---|---|---|---|
| Lagoa do Mato (retângulo, 2.760 km²) | 0,5 / 2 / 10 h | 1,4 / 5,5 / 27,6 | 1,50 / 6,02 / 30,10 | 2,40 / 9,59 / 47,97 |
| Espírito Santo | 0,5 / 2 / 10 h | 23 / 92 / 461 | 25 / 101 / 502 | 40 / 160 / 801 |
| Maranhão | 0,5 / 2 / 10 h | 165 / 659 / 3.297 | 180 / 719 / 3.595 | 286 / 1.146 / 5.730 |
| Brasil, uma passada | 0,5 / 2 / 10 h | 4.255 / 17.021 / 85.104 | 4.641 / 18.563 / 92.813 | 7.396 / 29.584 / 147.920 |

Contas (19/12/2026): horas = área / 1.000 x cenário; R$ = horas x preço por hora x 5,6801. Refazer com o valor medido. Com máquinas spot o custo cai cerca de 60% (us-west-2), ao preço de o trabalho poder ser interrompido e retomado.

Leitura: mesmo no cenário lento, uma passada no país inteiro em São Paulo fica abaixo de R$ 150 mil, enquanto um mapa novo custa milhões (Briefing). Com execução mensal num estado do tamanho do Maranhão, o cenário médio dá cerca de R$ 720 por mês (R$ 8,6 mil por ano) em us-west-2, só de computação; com a pessoa, ver seção 5.

## 5. Implantação, operação e manutenção

| Fase | O que entra | Custo de infraestrutura | Esforço de equipe `[ESTIMATIVA]` |
|---|---|---|---|
| Implantação num estado | instalar o pacote (ou a imagem Docker, se D6 existir), configurar a base oficial do estado e os limites por bioma, calibrar limiares com o PRODES ou dados do estado, treinar a equipe de análise para ler a fila e o mapa | zero de licença; uma máquina virtual ou servidor existente | 2 a 4 semanas de uma pessoa técnica, mais 1 a 2 dias de treinamento da equipe de análise |
| Operação | rodar mensal ou trimestralmente por quadrícula, publicar camadas e fila | seção 4 (computação) mais disco; em servidor próprio, só energia | poucas horas por rodada para conferir e publicar; automatizável |
| Manutenção | atualizar bibliotecas, ajustar a leitura quando sair nova versão da base de vegetação ou mudar a API de imagens, recalibrar limiares uma vez por ano | nenhum | alguns dias por ano de uma pessoa que programe em Python |

Os esforços acima são suposição do planejador, para dar ordem de grandeza; não entram no vídeo como número medido. Se entrarem no formulário, vão com "estimativa".

### Custo total anual de um estado, com pessoa (`[ESTIMATIVA]`, 19/12/2026)

Hipóteses: estado do porte do Maranhão (329.651 km²); execução mensal (12 passadas por ano) em us-west-2 sob demanda (seção 4); uma pessoa técnica que programe em Python, com custo total para o empregador (salário mais encargos) de R$ 12 mil por mês em tempo integral `[ESTIMATIVA]`, dedicando um quarto do tempo à operação e manutenção (R$ 3 mil por mês). O valor de R$ 12 mil é ordem de grandeza de profissional de TI pleno no setor público ou terceirizado, não vem de tabela consultada; `[CONFERIR]` com uma tabela salarial pública antes de citar o número exato.

| Cenário de tempo | Computação por ano (12 x passada) | Pessoa por ano | Total por ano | Parte da pessoa |
|---|---|---|---|---|
| Rápido (0,5 h por 1.000 km²) | R$ 2.160 | R$ 36.000 | R$ 38.160 | 94% |
| Médio (2 h) | R$ 8.628 | R$ 36.000 | R$ 44.628 | 81% |
| Lento (10 h) | R$ 43.140 | R$ 36.000 | R$ 79.140 | 45% |

Contas: computação = custo da passada no Maranhão (seção 4: R$ 180, R$ 719, R$ 3.595) x 12; pessoa = R$ 3.000 x 12. Sem disco e armazenamento (centavos por GB por mês, irrelevante nesta ordem de grandeza). Em servidor que o estado já tem, a computação cai para perto de zero e o custo é quase só a pessoa. A implantação inicial soma, uma vez, 2 a 4 semanas de uma pessoa (R$ 6 mil a R$ 12 mil na mesma hipótese) mais 1 a 2 dias de treinamento. Este total vira `[CUSTO_ANUAL_ESTADO]` no formulário e no pitch; refazer com o tempo medido (C2).

## 6. Uso do prêmio da Fase 2

O edital prevê até R$ 50 mil por solução acelerada, pagos conforme presença e entregas (Manual v3, `docs\formulario.md`); o valor pode ser menor. Plano `[ESTIMATIVA]`, em ordem de prioridade, ligado às entregas de `docs\escala.md` seção 3:

| Parte | Valor | Para quê |
|---|---|---|
| Desenvolvimento | cerca de R$ 30 mil (60%) | horas do participante para processar um estado inteiro por quadrícula, execução mensal automática, publicação por serviço OGC e pacote de implantação |
| Acurácia independente | cerca de R$ 10 mil (20%) | conferência de uma amostra de pontos em imagem de alta resolução, por pessoa contratada por horas, com protocolo de amostragem estratificada; mede a acurácia sem depender do PRODES |
| Computação do piloto | cerca de R$ 5 mil (10%) | várias passadas no estado-piloto em nuvem pública (seção 4: R$ 719 por passada no cenário médio) e armazenamento |
| Piloto com a equipe estadual | cerca de R$ 5 mil (10%) | treinamento, material para a analista e deslocamento, se houver |

Se o prêmio vier menor, corta-se nesta ordem: piloto presencial, computação (usar máquina própria), acurácia independente; o desenvolvimento fica. `[CONFERIR]` tributação do prêmio para pessoa física antes de fechar os valores.

## 7. Por que não há custo recorrente abusivo

- Nenhuma licença, assinatura ou cobrança por usuário, por imóvel ou por área.
- Nenhum serviço exclusivo de nuvem: roda em qualquer máquina Linux ou Windows com Python, inclusive no data center do próprio governo.
- Saídas em formatos abertos (GeoTIFF COG, GeoPackage, CSV, HTML), lidas por QGIS e GeoServer, que o governo já usa (o Sicar publica WFS em GeoServer, `geoserver.car.gov.br`).
- Se o fornecedor da implantação sair, o estado fica com o código, os dados e a documentação.

## 8. O que muda na versão 1 (C2)

- Trocar os três cenários pelo `H_POR_1000KM2` medido em Lagoa do Mato e Santa Maria de Jetibá (e dizer em qual máquina).
- Medir `GB_POR_1000KM2` e o pico de memória.
- Conferir a página de preços do S3 (transferência na mesma região) e o preço de disco.
- Preencher `[CUSTO_MUNICÍPIO]`, `[CUSTO_ESTADO]`, `[CUSTO_ANUAL_ESTADO]` e `[DISCO_MUNICÍPIO]` de `docs\respostas_formulario.md` e `[CUSTO_ANUAL_ESTADO]` do pitch.
- Conferir o custo mensal de pessoa técnica com fonte pública.
- Página do Briefing com "milhões" e "mais de 2 anos": conferida em 20/12/2026 (página 9 do PDF).
