# Plano de escala (versão 0.1)

> Este documento cita arquivos de trabalho que não são publicados (como `numeros.md`, `plano.md`, `formulario.md`, `respostas_formulario.md`, `backlog.md`, `log.md` e a pasta `saidas`).

Escrito em 19/12/2026 e revisto em 20 e 21/12/2026. As contas por estado das primeiras seções usam o tempo de 20/12 (`docs/custo.md`, seção 4), medido com rodadas em paralelo no notebook do projeto: valem como teto, e a extrapolação é estimativa. A medição mais nova está na seção 9.5.

**Este plano é do radar, que é opcional, e a tabela da seção 1 é de 19/12/2026.** A ponte, parte principal do projeto, já rodou nos 217 municípios do Maranhão, em menos de 3 horas de relógio, com 3 cálculos ao mesmo tempo, nos 139 do Tocantins, nos 246 de Goiás, em 223 do Piauí, em 77 de Mato Grosso do Sul e em 10 do Rio Grande do Sul (`docs/estado_inteiro.md`), num do Espírito Santo e em seis vizinhos como uma área só (`docs/regiao_contigua.md`).

Responde ao critério 4 do edital (7.10), "Potencial de escala", e prepara a conversa da Fase 2 (aceleração, que foca modelo de negócio e sustentabilidade).

Convenção: "medido" sai de arquivo de rodada citado; `[ESTIMATIVA]` é conta do projeto; "a conferir" ainda não foi checado na fonte.

## 1. Pronto hoje, Fase 2, depois

Só entra em "pronto hoje" o que está no código em 19/12/2026. O protótipo ainda não rodou de ponta a ponta numa área real; quando E1 e E2 fecharem, esta coluna é revista.

| Capacidade | Pronto hoje (código em 19/12) | Fase 2 (mar a jun/2027) | Depois |
|---|---|---|---|
| Trocar de área sem reescrever | sim: `config\lagoa_do_mato.yaml` e `config\santa_maria_de_jetiba.yaml`, lidas por `configuracao.py` | modelo de configuração por estado e por bioma | catálogo nacional de configurações |
| Buscar e baixar dados por programa | sim: STAC do Sentinel-2 (`mosaico.py`), IBGE, Sicar WFS, PRODES WFS, MapBiomas Coleção 10 (espelho público não oficial) e ESA WorldCover (`fontes.py`) | base oficial de vegetação do estado como fonte; MapBiomas pelo canal oficial, se houver acesso aberto | alertas (DETER, MapBiomas Alerta) como fontes adicionais |
| Memória limitada | sim: leitura e mediana em blocos de 512 x 512 pixels (`mosaico.py`, `blocos`) | – | – |
| Saídas abertas | sim: COG (`gravar_cog`), GeoPackage, CSV, HTML | publicar por serviço OGC | – |
| Acurácia declarada | sim: divisão calibração/teste em xadrez e métricas contra PRODES (`acuracia.py`) | acurácia por pontos com intervalo de confiança (D3, D4) em cada bioma | painel de acurácia por estado e por ano |
| Medir tempo e memória | parcial (conferido em 20/12): `execucao.json` (D2) grava duração e pico de memória por etapa, mas os arquivos existentes só trazem etapas rápidas (mapa, relatório, acurácia por pontos); o tempo dos mosaicos vem do campo `tempo_s` de `mosaico_*.json` | sim, em toda execução, inclusive mosaicos | – |
| Rodar por quadrícula do satélite | não: a grade hoje é o retângulo do município | sim | – |
| Várias áreas em paralelo | não | sim, um processo por quadrícula | fila de trabalhos em cluster |
| Execução mensal automática | não | sim (agendador, sem pessoa) | – |
| Limiares por bioma | parcial: limiares por área em `limiares.json`; campo `bioma` na configuração | calibrar um conjunto por bioma | recalibração anual automática |
| Integração com o Sicar | não; só arquivos abertos | camadas por serviço OGC e fila em CSV ou API simples | integração ao fluxo de análise do Sicar, conforme o MGI definir |

## 2. Do município ao estado e ao país

### Tamanhos

| Escala | Área (km²) | Imóveis no CAR | Quadrículas Sentinel-2, mínimo teórico |
|---|---|---|---|
| Lagoa do Mato (MA, IBGE 2105922) | 1.513 (retângulo processado 2.760) | 1.544 | 1 |
| Santa Maria de Jetibá (ES, IBGE 3204559) | 735 | 5.113 | 1 |
| Espírito Santo | 46.074 | 131.426 | 5 |
| Maranhão | 329.651 | 420.908 | 33 |
| Brasil | 8.510.418 | mais de 5,4 milhões | 851 |

Fontes: áreas da API de malhas do IBGE v3 (`servicodados.ibge.gov.br/api/v3/malhas/.../metadados`, consultada em 19/12/2026; municípios em `docs\plano.md` 11, 26/11/2026). Imóveis por município: `docs\dados.md`, WFS do Sicar, contagem de 19/12/2026, todas as situações (a contagem de 26/11 dava 1.538 e 5.104). Imóveis por estado: WFS do Sicar, `resultType=hits`, camadas `sicar:sicar_imoveis_ma` e `_es`, 19/12/2026, todas as situações de cadastro. Brasil: Briefing (`docs\plano.md` seção 1). Quadrículas: área dividida por 10.000 km² (a quadrícula MGRS do Sentinel-2 tem 109,8 km de lado, com cerca de 10 km de sobreposição); é limite inferior, o número real é maior por causa das bordas. (a conferir) contando por script as quadrículas que tocam cada área, com a grade MGRS oficial do Sentinel-2.

### Como cresce

1. **Município.** Como hoje: um comando, um arquivo de configuração, retângulo em volta do município.
2. **Estado.** Unidade de trabalho passa a ser a quadrícula do Sentinel-2, não o município: cada quadrícula vira um processo independente (mosaico, detecção), e só no fim o resultado é cortado por município e cruzado com os imóveis. Assim nenhum pixel é processado duas vezes e não há sobra de retângulo. Tempo do estado = horas por 1.000 km² x área / 1.000 / processos em paralelo. Com o tempo medido (`docs\custo.md` seção 4.1: de 2,22 a 3,63 horas por 1.000 km² para o produto de três mosaicos, central 2,86 medido em Lagoa do Mato), estimativa para o Maranhão (329.651 km²): de 731 a 1.195 horas de máquina, central 943 h; com 4 processos em paralelo, cerca de 183 a 299 h de relógio (central 236 h, 10 dias); com um processo por quadrícula (33), cerca de 22 a 36 h (central 29 h). Para o Espírito Santo (46.074 km²): de 102 a 167 h de máquina, central 132 h. Contas minhas, extrapolação linear; não inclui limite de rede, reprojeção entre quadrículas nem memória. Estimativa, não medida.
3. **País.** Mesma lógica, com configuração por bioma (seis biomas terrestres) e base de vegetação por estado. Uma passada nacional é um lote de algumas centenas a mil e poucos processos, que cabe numa fila de trabalhos comum (por exemplo, um servidor com vários núcleos ou um grupo de máquinas virtuais desligadas no fim). Custo por passada em `docs\custo.md` seção 4.

### Calibração por bioma

Os limiares (queda de NDVI e NDVI final) dependem da vegetação: floresta densa, cerrado que perde folha na seca e campo nativo respondem diferente. Plano: um conjunto de limiares por bioma, calibrado na metade de calibração e medido na metade de teste, usando o PRODES do bioma (o INPE publica PRODES para todos os biomas (a conferir) cobertura e anos por bioma). Lagoa do Mato dá o Cerrado; Santa Maria de Jetibá, a Mata Atlântica. Amazônia, Caatinga, Pampa e Pantanal ficam para a Fase 2 ou depois, e isso é dito.

## 3. Fase 2 (aceleração, 08/03 a 18/06/2027, Demoday em 10/06, segundo o Manual v3)

Objetivo: sair de "funciona em dois municípios" para "um estado roda todo mês e a equipe de análise usa a fila".

| Mês | Entrega | Marco verificável |
|---|---|---|
| 1 | Processamento por quadrícula e em paralelo; registro de tempo e custo por execução | Maranhão inteiro processado uma vez, com tempo e custo reais |
| 2 | Base oficial de vegetação do estado-piloto no lugar do MapBiomas de espelho; limiares por bioma; amostra de pontos conferidos em imagem, para medir a acurácia sem depender do PRODES | acurácia declarada por bioma no estado-piloto |
| 3 | Execução mensal automática; camadas publicadas por serviço OGC (WMS para ver, OGC API Features ou WFS para baixar), em GeoServer, o mesmo programa que o Sicar já usa para seus serviços públicos | a camada do mês abre no QGIS por URL, sem baixar arquivo |
| 3 a 4 | Teste com uma equipe estadual de análise: a fila priorizada usada numa rotina real | relatório de uso: quantos imóveis analisados a partir da fila, tempo por análise (a medir no teste; não existe medida hoje) |
| 4 | Pacote de implantação: imagem Docker, guia de instalação, manual da analista, modelo de contrato de serviço | outro estado consegue instalar seguindo só o guia |

Quem opera: o próprio estado (órgão ambiental estadual), em servidor próprio ou nuvem contratada, ou um serviço federal centralizado que processa o país e publica uma camada por estado. Os dois modelos usam o mesmo código; a escolha é do MGI e dos estados.

## 4. Integração com o Sicar

- **Sem retrabalho:** o radar não substitui a base de referência nem o sistema do estado. Ele publica duas coisas que se encaixam no que já existe: uma camada "onde a base ficou velha" e uma fila de imóveis priorizados.
- **Formatos abertos:** GeoTIFF COG e GeoPackage para arquivos; CSV para a fila; WMS e OGC API Features ou WFS para serviço. O Sicar já publica WFS (`geoserver.car.gov.br`), então o caminho técnico existe.
- **Chave de ligação:** o código do imóvel do CAR (o mesmo do WFS do Sicar). Nos vídeos e em material público, o código é escondido: o mapa de demonstração no GitHub Pages não traz `cod_imovel` (imóveis como "Imóvel 01, 02..." ou só as áreas de indício de perda), porque associar um imóvel identificável a "perda" em página pública é um risco para o produtor, mesmo sendo o código público no Sicar.
- **O que depende do governo:** em que ponto do fluxo de análise a fila entra, e se a camada de defasagem dispara reanálise automática. Isso é definido com o MGI e os estados na Fase 2; não é vendido como pronto.

## 5. Depois da aceleração: sustentabilidade

Modelo: **código aberto e gratuito + serviço pago de implantação, suporte e evolução.**

- O software segue Apache 2.0, gratuito para qualquer estado, universidade ou órgão. Ninguém paga licença, e quem implantar não prende o cliente. A licença garante que o código publicado continua disponível a quem já o tem; não é promessa de manutenção eterna por uma pessoa.
- Receita: contratos de implantação por estado (configuração, calibração, treinamento), suporte e operação mensal, e evolução sob encomenda (nova fonte de dados, novo bioma, integração). Preço por projeto ou por mês de operação, nunca por usuário ou por imóvel.
- Instrumentos de contratação pública a avaliar com o MGI: Contrato Público para Solução Inovadora (Marco Legal das Startups, Lei Complementar 182/2021) e encomenda tecnológica (Lei 10.973/2004, art. 20). (a conferir) com quem conhece compras públicas antes de citar no pitch; hoje o pitch só diz "implantação e suporte como serviço".
- Outras fontes possíveis: fundos e programas ambientais que financiam monitoramento e o CAR, e parceria com universidades para calibração por bioma. (a conferir) nomes e regras antes de citar.
- Custo para o governo continuar sozinho, se quiser: computação de cerca de mil reais por estado do porte do Maranhão por passada (de R$ 800 a R$ 1.300, estimativa a partir do tempo medido) e uma pessoa técnica em tempo parcial. Somados, para esse estado com execução mensal, cerca de R$ 48 mil por ano no cenário central (faixa de R$ 46 mil a R$ 52 mil), dos quais cerca de 75% é a pessoa (`docs\custo.md`, seção 5; `[ESTIMATIVA]`).
- Uso do prêmio da Fase 2 (até R$ 50 mil, condicionado a presença e entregas, Manual v3): `docs\custo.md`, seção 6.

## 6. Riscos

| Risco | Efeito | Resposta |
|---|---|---|
| Acurácia cai em biomas não testados (Amazônia, Caatinga, Pampa, Pantanal) | muito alarme falso ou perda não detectada | limiares por bioma e acurácia declarada por bioma; não prometer país inteiro antes disso |
| Cerrado na seca e queimadas parecem desmatamento | falso alarme | mesma estação nas duas épocas, área mínima, e no futuro uma terceira data para confirmar |
| Base usada (MapBiomas 2024, de espelho não oficial; WorldCover 2021 como sensibilidade) diferente da base oficial do estado | o radar mede a defasagem de uma base que não é a do Sicar | usar a base oficial do estado na implantação; dizer qual base foi usada; o teste de sensibilidade mostra quanto o resultado depende da base |
| Fonte de dados muda de acesso ou some (em 12/2026 não conseguimos acesso oficial sem login ao MapBiomas, e o espelho usado é de terceiros, `docs\dados.md`) | etapa de download quebra | fontes isoladas em `fontes.py`; base alternativa já configurada (WorldCover); mais de uma fonte de Sentinel-2 (Earth Search, Copernicus Data Space, Planetary Computer) |
| WFS do Sicar lento ou fora do ar para estados grandes | cruzamento atrasa | baixar uma vez por mês e guardar; cruzar com arquivo local |
| Lista lida como acusação | dano a produtores, resistência ao uso | a fila prioriza análise, não acusa ("indício de perda"); frase fixa em todas as telas; ninguém é nomeado; material público sem código de imóvel |
| Dependência de uma pessoa só (trabalho individual) | continuidade | código documentado, testes, decisões registradas; modelo de serviço permite equipe na Fase 2 |

## 7. O que muda na versão 1 (S2)

- Feito em 20/12/2026: tempo do estado com a conta à vista (seção 2, "Como cresce"). Falta rodada isolada, sem concorrência, para trocar o teto por tempo real.
- Contar as quadrículas MGRS reais de MA, ES e Brasil por script.
- Revisar a coluna "pronto hoje" com o que E2, E5 e D2 entregarem.

## 8. Medição numa quadrícula inteira (A1)

Tarefa A1 de `docs\backlog.md`, 20/12/2026. Arquivos em `saidas\escala\` (`log_*.txt`, `pico_ram.csv` de cada tentativa); script em `ferramentas\escala\medir_quadricula.py`. **Não há tempo medido de quadrícula inteira: o notebook não tem memória para isso.** Esta seção registra o limite do notebook; a medição de verdade vai para uma máquina mais forte (`docs\prompt_escala_maquina_forte.md`).

- Quadrícula MGRS 23MPP (EPSG:32723, 109,8 km de lado, 10.980 x 10.980 pixels de 10 m, cerca de 12.056 km²; origem 600000 E, 9400000 N lida do `proj:transform` dos COGs do Earth Search). Contém Lagoa do Mato (STAC, 19 cenas jun-ago/2024 só desta quadrícula). Parâmetros iguais aos da validação: 10 m, nuvem máxima 60%, até 40 cenas por quadrícula, 6 threads, 2024-06-01 a 2024-08-31. Nenhum outro mosaico nem vídeo rodando (conferido por script antes de cada tentativa).
- Quadrícula inteira: abortada aos 30 s. O processo chegou a 2.537 MB (matriz de 5 bandas em float32, cerca de 2,4 GB) e a RAM livre do sistema caiu a 278 MB, abaixo do piso de 300 MB que pus no script. Metade da quadrícula (cerca de 6.000 km²): abortada aos 251 s com pico do processo de 2.991 MB e RAM livre do sistema em 6 MB. Em nenhum caso o processo chegou ao teto de 7 GB: o que acaba é a RAM da máquina (10,3 GB no total, cerca de 2 a 2,8 GB livres antes de começar, o resto com navegador e sistema).
- Quatro quartos em sequência (cada um um processo, cerca de 0,6 GB de matriz, RAM livre estável perto de 2,3 GB) estavam rodando bem, mas interrompi aos 155 s do primeiro quarto por mudança de plano; nenhum quarto terminou. Não há `tempo_s`, cenas nem % sem dado de quadrícula.
- `montar_mosaico` guarda a matriz inteira da área em memória (5 bandas x 4 bytes x pixels) e `gravar_cog` copia parte dela; por isso a RAM cresce com a área, e uma quadrícula pede cerca de 3 a 4 GB só do processo, além do sistema. Em blocos de 512 x 512, como diz a seção 1, vale para a leitura, não para a matriz de saída. Isso é limite de implementação (Fase 2: gravar por faixas), não do método.
- Comparação com `docs\numeros.md` seção 6 (média de 1,06 h por 1.000 km² por mosaico, medida em rodadas em paralelo): ainda **não comparável**, sem tempo medido. Só como conta minha, a 1,06 h por 1.000 km² uma quadrícula de 12.056 km² levaria cerca de 12,8 h, e esse número é teto estimado, não medição. A seção 6 não foi alterada (é a tarefa A2).

## 9. Mosaico por blocos com gravação incremental (20/12/2026)

Resposta ao limite da seção 8. `montar_mosaico` não guarda mais a matriz da área: cada bloco (padrão 512 x 512 px, opção `--bloco-px`) é lido, mascarado pelo SCL, reduzido a mediana e percentil e gravado direto num GeoTIFF temporário em disco (`GravadorCOG`); no fim, o temporário vira COG (a conversão lê do disco, em blocos). A contagem de cenas válidas passa a ser um histograma acumulado (`ContagemCenas`), não um raster de uint16.

- **Memória:** cerca de cenas x 3 bandas x bloco² x 4 bytes (mais cópias do cálculo), constante em relação à área. Com 18 cenas e blocos de 512 foram cerca de 600 MB de pico. Bloco maior gasta mais RAM (2048 px com 40 cenas pediria mais de 2 GB só para as bandas); por isso o padrão ficou em 512 e não em 2048. Para máquina com mais RAM, `--bloco-px 1024` reduz o número de leituras.
- **Resultado:** idêntico bit a bit ao anterior (mesma quantização `quantizar`, mesmas medianas). Conferido em Lagoa do Mato, época de validação (base, 2024-06-01 a 08-31, 18 cenas), janelas de 5 km (501 x 501 px) e de 20 km (2.001 x 2.001 px): zero pixels diferentes, mesma grade, mesmas estatísticas do JSON (18 cenas, 0,0% sem dado, mediana de 18 cenas válidas). Teste offline com cenas sintéticas compara blocos de 32, 50 e 4.096 px com o cálculo da área inteira.
- **Pico de RAM do processo (RSS, amostrado a cada 0,5 s com `scripts\medir_ram_mosaico.py`, mosaico único, notebook de 10 GB):**

| Janela | Antes | Depois | Tempo (antes / depois) |
|---|---|---|---|
| 5 km | 603 MB | 608 MB | 60 s / 62 s |
| 20 km | 790 MB | 696 MB | 1.447 s / 1.286 s |

- **Leitura honesta:** nessas janelas a matriz de saída era pequena (cerca de 80 MB aos 20 km), então o ganho medido é pequeno (cerca de 94 MB aos 20 km); o pico é dominado pelo bloco e pelo cache do GDAL. O ganho de verdade está na escala: o que crescia com a área (cerca de 2,4 GB e mais a cópia na gravação, numa quadrícula de 12 mil km²) agora é constante. **A quadrícula inteira não foi rodada** (instrução do trabalho); a premissa de pico constante está sustentada pelo código e pelas duas janelas (área 16 vezes maior, pico não cresceu), e a confirmação numa quadrícula fica para a máquina mais forte. O tempo é praticamente o mesmo (a diferença entre as rodadas é ruído de rede).
- **Pendente:** `montar_rgb` (cor natural, 20 m) ainda guarda a área inteira (3 bandas); cabe a mesma troca se a área RGB crescer.

### 9.1 Diagnóstico do salto de RAM na quadrícula inteira (20/12/2026)

**Corrigido em 21/12: a causa apontada nesta seção estava errada. Ver a seção 9.2.** O texto fica como registro.

Medição: `saidas\escala\tentativa_inteira_blocos_abortada_ram\pico_ram.csv` (23MPP, 10.980 x 10.980 px, 19 cenas). O RSS subiu devagar até cerca de 1,26 GB e saltou para 3,9 GB em segundos (aos 270 s); em quartos ficou em 0,4 a 1,1 GB (pico 2,1 GB).

- **Causa provável (por leitura de código, sem rodar mosaico):** `VSI_CACHE_SIZE=50 MB` vale **por arquivo aberto**, não para o processo. Cada cena abre 4 COGs (red, nir, swir22 e SCL); com 19 cenas são 76 arquivos, e 76 x 50 MB = 3,8 GB, exatamente o teto observado (3.884 MB). Em quartos, cada arquivo lê menos bytes e o cache enche menos (pico 2,1 GB). O salto brusco é o cache dos arquivos enchendo quando a leitura chega a tiles grandes/remotos mais distantes. Isso cresce com a área lida e com o número de cenas, não com o bloco.
- **Descartados por leitura e teste sintético:** máscara/contagem totais (a contagem é histograma, `ContagemCenas`), leitura sem janela (todas as leituras usam `window`), lista de blocos (`blocos` é gerador), rasterização do footprint (não existe), cópia na conversão para COG (`rio_copy` com driver COG lê do disco em blocos; ocorre depois do laço e o `.tmp.tif` só tinha 8 bytes na hora do aborto, ou seja, ainda no laço de leitura). Teste novo com `tracemalloc` confirma que nenhuma alocação numpy proporcional à área ocorre em `montar_mosaico`.
- **Correção:** `_ambiente_gdal()` (usado por `montar_mosaico` e `montar_rgb`) com `VSI_CACHE_SIZE` de 2 MB por arquivo (teto de cerca de 150 MB para 76 arquivos) e `GDAL_CACHEMAX` de 256 MB. Não altera o cálculo: resultado bit a bit idêntico (testes de equivalência passam). Pode custar um pouco de tempo de rede por menos reaproveitamento de bytes; o `GDAL_HTTP_MERGE_CONSECUTIVE_RANGES` continua ativo.
- **A confirmar na rodada noturna:** (1) que o RSS da quadrícula inteira fica abaixo de cerca de 1,5 GB; (2) se o tempo piorou com o cache menor (se sim, tentar 8 MB); (3) se ainda houver salto, o próximo suspeito é a memória de trabalho do `WarpedVRT` (reprojeção, `warp_mem_limit`, 76 VRTs sobre a grade inteira) e o `GDAL_CACHEMAX` do cache de blocos; medir com `scripts\medir_ram_mosaico.py`.
- **Achado extra (desempenho):** `np.nanpercentile` roda um laço Python por pixel e levava cerca de 11 s por bloco de 250 x 250 com 3 cenas (a maior parte do tempo do mosaico). Foi trocado por `_nanpercentil_eixo0` (ordena o eixo das cenas e interpola com a mesma fórmula do numpy), idêntico bit a bit em teste com q de 0 a 100, 1 a 18 cenas e pixels sem dado. O tempo real por bloco com 19 cenas deve cair bastante; medir na rodada noturna.
- **Teste de memória:** `test_mosaico_nao_aloca_proporcional_a_area` mede o pico de alocação numpy (`tracemalloc`) em áreas de 0,36 e 5,8 Mpx (16x) e exige que não cresça (medido: cerca de 33 MB nas duas). Não cobre a memória nativa do GDAL (cache de rede), que é o que a correção do `VSI_CACHE_SIZE` ataca.

### 9.2 Causa real do salto de RAM (21/12/2026)

A rodada da quadrícula inteira com a correção da seção 9.1 (commit f931bc9) falhou do mesmo jeito: RSS parado em 1,26 GB até os 255 s e 5,2 GB aos 265 s, sem nenhum bloco gravado (`saidas\escala\tentativa_inteira_f931bc9\`).

- **Causa:** a quadrícula inteira usa **236 cenas, não 19**. A busca devolve as cenas das 9 quadrículas que tocam o retângulo (a 23MPP e as vizinhas; 36 são da própria 23MPP), e cada bloco lia e empilhava todas, inclusive as que não têm imagem ali. Só a pilha de um bloco de 512 px dava 708 MB, e as cópias do cálculo da mediana multiplicavam isso. Um quarto da quadrícula usa 72 cenas. O número de 19 cenas das seções anteriores está errado.
- **Correção:** cada bloco só lê as cenas cuja imagem o cobre (`janela_da_cena`, a partir dos metadados do STAC), pula as que estão todas inválidas nele pelo SCL, sem baixar as bandas, e fecha os arquivos das que já ficaram para trás.
- **Resultado:** idêntico bit a bit. Em dados reais, zero pixels diferentes em duas janelas: 5 km em Lagoa do Mato (18 cenas) e 3 km no canto noroeste da 23MPP, onde quatro quadrículas se sobrepõem (72 cenas). Teste offline com cenas parciais, vizinhas e só com nuvem também dá igual.
- **O que continua valendo da 9.1:** o limite do cache por arquivo e o percentil vetorizado, que não mudam o resultado.
- **Pendente:** confirmar pico e tempo na quadrícula inteira.

### 9.3 Leitura por ladrilho (21/12/2026)

Com a memória resolvida, a quadrícula inteira passou do ponto de falha (pico de 1,9 GB no início, depois 0,5 a 0,7 GB), mas foi interrompida aos 30 min porque levaria de 8 a 11 h `[ESTIMATIVA]`. O tempo era quase todo de rede: por bloco de 512 px com 18 cenas, 24 a 42 s de leitura e 1,2 s de cálculo.

- **Causa:** as bandas de 10 m vêm em ladrilhos de 1.024 px. Lendo de 512 em 512, cada bloco baixava de novo o ladrilho inteiro.
- **Medido no interior da 23MPP (18 cenas, 16 leituras simultâneas, uma rodada por configuração, cada uma numa janela diferente):** uma área de 1.024 x 1.024 px em quatro blocos de 512 levou 60 a 66 s e baixou 378 a 388 MB; num bloco só, 16 a 20 s e 85 a 118 MB. Mudar o cache de rede não ajudou.
- **Leituras simultâneas:** de 6 para 16, a leitura por bloco caiu de cerca de 34 s para 20 s em média; 32 não melhorou.
- **Mudança:** o padrão passou a blocos de leitura de 1.024 px, alinhados aos ladrilhos da cena que mais cobre a área, com o cálculo em pedaços de 512 px, e 16 leituras simultâneas. Resultado idêntico bit a bit nas duas janelas reais da seção 9.2.
- Os tempos de município já publicados são do código anterior e não foram medidos de novo.

### 9.4 Menos memória por bloco (21/12/2026)

A quadrícula inteira com a leitura por ladrilho rodou 77 min e foi encerrada por pouca memória no notebook, sem terminar (pico do processo de 3,2 GB). Não há tempo final dessa rodada.

- **Mudança:** as bandas lidas ficam em inteiro de 16 bits, como no arquivo, e só viram reflectância no pedaço em cálculo, que passou de 512 para 256 px.
- **Medido:** janela de 5 km (18 cenas), pico de 632 para 377 MB; um bloco no canto noroeste da 23MPP (72 cenas, o caso mais pesado), 1.163 MB. Resultado idêntico bit a bit nas duas janelas reais da seção 9.2.
- A medição passou a ser feita em quatro quartos em sequência, com retomada (`--quartos --continuar`), para uma queda não perder tudo.

### 9.5 Quadrícula inteira medida (21/12/2026)

A quadrícula 23MPP inteira (12.056 km², 10.980 x 10.980 px de 10 m, junho a agosto de 2024) rodou até o fim no notebook do projeto, sozinha, em quatro quartos em sequência. Fonte: `saidas\escala\quadricula_23MPP\medicao.json` e `pico_ram.csv`, commit 99e50f3.

| Medida | Valor |
|---|---|
| Tempo de um mosaico | **7.602 s (2 h 07)**; por quarto: 1.503, 1.798, 1.745 e 2.558 s |
| Por 1.000 km² | **0,175 h** por mosaico |
| Pico de memória do processo | 2.323 MB (quarto 4); os outros, de 1.283 a 1.354 MB |
| Cenas distintas | 235, com as das quadrículas vizinhas |
| Pixels sem dado | 0,0% |
| Disco | 1,4 GB (5 bandas) |

- **Estimativa para um estado:** com três mosaicos por passada, 0,53 h por 1.000 km². Maranhão, cerca de 173 h de máquina (43 h com 4 processos). Com o ritmo de Lagoa do Mato (seção 9.6), o dobro. **Usar a faixa de 173 a 346 h**, sem contar limite de rede. Extrapolação linear, não medida.
- **Comparação com o código anterior:** a média era 1,06 h por 1.000 km² por mosaico, cerca de 6 vezes mais. Parte da diferença não vem do código: aquelas rodadas dividiam a rede e a máquina com outras.
- **Limites:** uma rodada só, num notebook, numa rede e num dia. O notebook estava ligado para uso normal.

### 9.6 Lagoa do Mato com o código novo (21/12/2026)

Mesmo retângulo, período e 18 cenas do mosaico base usado no produto, rodando sozinho.

- **Tempo:** 3.507 s (58 min), contra 11.949 s na rodada antiga, que dividia a rede com outras. São 0,35 h por 1.000 km², o dobro da quadrícula. Não investiguei o motivo; hipóteses são a reprojeção entre sistemas de referência, que desalinha a leitura dos ladrilhos, e a rede no horário.
- **Memória:** pico de 620 MB.
- **Resultado quase idêntico:** 29 valores diferentes em 139.112.855, só na banda SWIR e no percentil do NBR, com diferença máxima de 0,0003. Red, NIR e percentil do NDVI saíram idênticos. A causa provável é o arredondamento na reamostragem da SWIR de 20 para 10 m, que depende do tamanho do bloco lido. Portanto, "idêntico bit a bit" nas seções 9.2 a 9.4 vale para as duas janelas testadas, não para qualquer área. A detecção não foi refeita com este mosaico.
