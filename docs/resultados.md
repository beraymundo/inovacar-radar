# Resultados das rodadas reais (E2)

Rodadas feitas em 2026-12-19 e 2026-12-20, por um agente executor, sem editar `src\` nem `tests\`. Código: etapas de mosaico e da primeira calibração com o código anterior ao commit d335fe9; calibração final, detecção, cruzamento, mapa, base atualizada e relatório com o código de d335fe9 (camada NBR para manchas grandes, calibração em 2 etapas, acurácia consistente com `detectar`, `base`, `relatorio`).

Linguagem: o que está aqui é "concordância com o PRODES/INPE" e "indício de perda". O PRODES mapeia só corte raso; perda menor, degradação e rebrota ficam fora da referência e contam como falso positivo. Nada abaixo é "desmatamento confirmado" nem foi conferido em campo.

## O que é medido e o que é estimativa

- **Medido, oficial na origem:** nº de cenas, % sem dado, tempos, hectares e contagens produzidos pelo próprio pipeline (arquivos `mosaico_*.json`, `acuracia.json`, `resumo.json`, `base_atualizada.json`), tamanhos em disco (soma dos arquivos). Pico de memória: amostrado a cada 30 s no processo e nos filhos; pode subestimar picos curtos.
- **Medido contra referência:** precisão, revocação e F1 por área (pixels de 10 m) contra o PRODES 2025 (referência do INPE), só dentro do município e onde há dado.
- **Estimativa minha / limitação:** (a) o PRODES não é verdade de campo; (b) a "taxa de alarme falso" do ES é apenas o complemento da precisão contra o PRODES, e qualquer área que o PRODES não marcou conta como alarme falso, mesmo que haja perda real; (c) o índice de defasagem é a perda detectada dividida pela vegetação nativa da base, não um erro oficial do MapBiomas; (d) o mapa `mapa.png` foi olhado por mim, sem conferência em imagem de alta resolução nem em campo.

## Resumo

| Rodada | Pasta | Cenas (antes/depois) | % sem dado | Perda (ha) | Polígonos | Imóveis com indício (total; alta/média/baixa) | Defasagem da base |
|---|---|---|---|---|---|---|---|
| Lagoa do Mato, validação (calibrada aqui) | `saidas\lagoa_do_mato\validacao` | 18 / 23 | 0,0 / 0,0 | 5.964,4 | 324 | 272; 83 / 97 / 92 | 2,747% |
| Lagoa do Mato, atual (2024 x 2026) | `saidas\lagoa_do_mato\atual` | 18 / 24 | 0,0 / 0,0 | 3.510,0 | 136 | 195; 68 / 57 / 70 | 1,617% |
| Santa Maria de Jetibá, validação (sem recalibrar) | `saidas\santa_maria_de_jetiba\validacao` | 54 / 57 | 0,0 / 0,0 | 24,7 | 14 | 21; 2 / 10 / 9 | 0,039% |
| Lagoa do Mato, validação, base WorldCover (sensibilidade) | `saidas\lagoa_do_mato_worldcover\validacao` | 18 / 23 (mosaicos copiados da rodada MapBiomas) | 0,0 / 0,0 | 6.033,6 | 334 | 273; 80 / 99 / 94 | 2,697% |

Limiares usados em todas as rodadas (calibrados só em Lagoa do Mato, validação, metade "calibração" do xadrez de blocos de 5 km): queda de NDVI 0,30; NDVI final máximo 0,50; camada de manchas grandes (>= 12 ha): queda de NBR 0,30 e NBR final máximo 0,20. Não foram recalibrados nas demais rodadas (`limiares_usados.json` registra a origem). Grade de Lagoa do Mato: 4.669 x 5.959 pixels de 10 m. Todas as rodadas tiveram 0,0% de pixel sem dado (mediana de 18 a 22 cenas válidas por pixel em Lagoa do Mato; 9 a 11 no ES).

Índice de defasagem da base: Lagoa do Mato validação, 5.964,4 ha de 217.113,0 ha de vegetação nativa da base = 2,747%; atual, 1,617%; ES, 24,7 de 63.168,3 ha = 0,039%; WorldCover, 6.033,6 de 223.697,1 ha = 2,697%. A rodada atual detecta menos que a de validação mesmo cobrindo um intervalo maior; causa investigada em 2026-12-20, ver o parágrafo "Por que a atual detecta menos" abaixo. Não tratar como "menos desmatamento em 2026".

## Concordância com o PRODES 2025 (por área, pixels de 10 m)

Área avaliada: 151.275,9 ha em Lagoa do Mato; 73.526,8 ha no ES. Referência PRODES em Lagoa do Mato: 6.032,8 ha.

### Lagoa do Mato, validação (MapBiomas 2024)

| Recorte | Precisão | Revocação | F1 | Previsto (ha) | Referência (ha) | Acerto (ha) |
|---|---|---|---|---|---|---|
| **Teste** (metade do xadrez não usada na calibração) | 0,7549 | 0,7387 | 0,7467 | 2.859,0 | 2.921,8 | 2.158,2 |
| Calibração (metade usada para escolher limiares; otimista) | 0,7947 | 0,7932 | 0,7939 | 3.105,5 | 3.111,1 | 2.467,8 |
| Área toda (inclui a calibração) | 0,7756 | 0,7668 | 0,7712 | 5.964,4 | 6.032,8 | 4.626,0 |
| Área toda, sem os 2 maiores polígonos do PRODES (2.557,9 ha, 42%) | 0,6627 | 0,7568 | 0,7067 | 3.968,4 | 3.474,9 | 2.629,9 |
| Teste, sem os 2 maiores | 0,6915 | 0,7556 | 0,7221 | 2.271,2 | 2.078,4 | 1.570,4 |
| Calibração, sem os 2 maiores | 0,6243 | 0,7587 | 0,6849 | 1.697,2 | 1.396,5 | 1.059,5 |

O número a citar como acurácia honesta é o do **teste** (F1 0,747). O da área toda mistura os dados da calibração. Dentro da vegetação nativa da base, a revocação da área toda é 0,786 (teste 0,758).

Revocação por classe de tamanho do polígono PRODES (área toda; teste entre parênteses):

| Classe | Polígonos | Referência (ha) | Revocação |
|---|---|---|---|
| menor que 5 ha | 159 | 218,7 | 0,308 (0,354) |
| 5 a 50 ha | 102 | 935,2 | 0,532 (0,490) |
| maior que 50 ha | 21 | 4.879,0 | 0,832 (0,808) |

Ou seja, o radar acerta bem as grandes áreas e perde boa parte das pequenas, justamente as comuns no pequeno produtor.

"Dentro da máscara": os números acima já são só dentro do município, onde há dado do Sentinel-2 e, para a revocação, dentro da vegetação da base (linha "revocação dentro da vegetação da base" acima). Não há outra máscara separada.

Comparação com o código anterior (mesma rodada, antes de d335fe9, `acuracia_codigo_antigo.json`): F1 da calibração 0,7025 (precisão 0,775, revocação 0,642), limiares 0,30 e 0,50 sem camada NBR, 5.172 ha e 264 imóveis. A camada NBR subiu a revocação de 0,64 para 0,77 com precisão parecida.

### Lagoa do Mato, validação, base WorldCover (sensibilidade, mesmos limiares, sem recalibrar)

Mosaicos copiados da rodada MapBiomas (a base não entra no mosaico). `acuracia_sem_recalibrar.json` traz só o resultado da área toda, sem divisão teste x calibração.

| Recorte | Precisão | Revocação | F1 |
|---|---|---|---|
| Área toda | 0,7787 | 0,7788 | 0,7788 |
| Área toda, sem os 2 maiores | 0,6694 | 0,7782 | 0,7197 |

Por tamanho: menor que 5 ha, revocação 0,336; 5 a 50 ha, 0,603; maior que 50 ha, 0,832. O resultado é quase igual ao da base MapBiomas (F1 0,771 contra 0,779 na área toda), então o método não depende da escolha entre as duas bases nesta área. Não é um teste independente da calibração (os limiares saíram da rodada MapBiomas).

### Santa Maria de Jetibá, validação (limiares de Lagoa do Mato, sem recalibrar): taxa de alarme falso

Referência PRODES 2025 na área: 41,6 ha (45 polígonos, 43 menores que 5 ha, 2 de 5 a 50 ha, nenhum maior que 50 ha). O radar marcou 24,7 ha em 14 polígonos; 7,4 ha coincidem.

| Recorte | Precisão | Revocação | F1 |
|---|---|---|---|
| Área toda | 0,2991 | 0,1779 | 0,2231 |
| Sem os 2 maiores polígonos (8,1 ha removidos) | 0,1356 | 0,0812 | 0,1016 |

Interpretação: a taxa de alarme falso é o complemento da precisão, 70%, mas em termos absolutos são 17,3 ha de "alarme" em 73.527 ha avaliados (0,024% da área; 0,027% da vegetação da base, 63.168 ha). Foram 21 imóveis com indício (2 de prioridade alta), de 5.113 analisados. O PRODES do ES é quase todo de polígonos pequenos e o radar tem revocação baixa nessa classe, então o método quase não "enxerga" a perda real do ES (revocação 0,18). Conclusão honesta: **o radar não alarma em excesso em Mata Atlântica, mas também detecta pouco**; não se sustenta dizer que generaliza com a mesma qualidade do Cerrado. Com 43 polígonos pequenos como referência, o número é pouco robusto estatisticamente. Não conferi os 14 polígonos do ES em imagem.

### Lagoa do Mato, atual

Sem PRODES de referência para 2025-2026 na época atual (acurácia não se aplica). Só indícios: 3.510,0 ha em 136 polígonos; 2.850,3 ha dentro de imóveis do CAR e 659,7 ha fora; 195 imóveis com indício (68 alta, 57 média, 70 baixa).

**Por que a atual detecta menos (E2-02, investigado em 2026-12-20; contas minhas, aproximação em pixels de 10 m).** Os mosaicos base de validação e atual são idênticos (mesmas 18 cenas, mesmos valores nas bandas red, nir e swir22, diferença máxima 0), então a diferença vem do mosaico final. O de 2025 é escuro em todas as classes (NDVI médio da vegetação fora do PRODES 2025: 0,713 em 2024, 0,584 em 2025, 0,682 em 2026; pasto estável: 0,420, 0,334, 0,483), e o de 2026 volta ao nível de 2024. Nas áreas do PRODES 2025 com vegetação na base (5.883 ha), o NDVI vai de 0,776 (2024) a 0,363 (2025) e 0,557 (2026): 82% dos pixels ficam abaixo de 0,50 em 2025 e só 34% em 2026. Dos 5.964 ha da validação, 3.944 ha somem na atual, quase todos por falharem nas duas condições (queda de NDVI acima de 0,30 e NDVI final abaixo de 0,50). Dos hectares detectados, 77,6% caem no PRODES 2025 na validação e 55,6% na atual. Conclusão: a diferença é esperada num detector de duas datas (área limpa em 2025 que reverdece até 2026 sai do alerta) e não é defeito do mosaico; os 3.510 ha são "perda ainda não recuperada em 2026". Também há indício de que 2025 foi anômalo (escuro até em pasto), por razão não investigada. Recomendação: declarar a diferença, não recalibrar, e, se for preciso capturar limpezas revegetadas, usar uma época intermediária (2025) com união das detecções (7.454 ha), em vez de "mínimo do NDVI". Detalhes e números em `docs\bugs.md` (E2-02) e `saidas\exp_atual\comparacao_validacao_atual.json`.

## Tempo, memória e disco

Todas as rodadas de mosaico correram em paralelo na mesma máquina (rede de cerca de 6,7 MB/s no total, 9,8 GB de RAM, cerca de 0,6 a 1,8 GB livres durante as rodadas). Os tempos de mosaico estão, portanto, inflados pela concorrência e pela rede; não use como tempo de produto.

| Rodada | Mosaico base | Mosaico final | Demais etapas (acurácia, detectar, cruzar, mapa, base, relatório) | Pico de memória do processo (amostrado) |
|---|---|---|---|---|
| Lagoa do Mato, validação, `executar --calibrar` | 7.406 s (2 h 3 min) | 9.137 s (2 h 32 min) | cerca de 60 s no `executar`; depois 243 s (acurácia recalibrada, novo código) + cerca de 45 s das demais | 0,9 GB (`executar`); 1,1 GB (acurácia) |
| Lagoa do Mato, atual | 11.949 s (3 h 19 min) | 12.106 s (3 h 22 min) | cerca de 40 s | 1,6 GB |
| Santa Maria de Jetibá, validação | 5.877 s | 5.761 s | cerca de 40 s | 1,9 GB |
| Lagoa do Mato, WorldCover | não refeito | não refeito | cerca de 55 s | pequeno (processos curtos, não amostrados) |

Total de relógio da rodada completa de Lagoa do Mato em `executar --calibrar`: 16.601 s (4 h 37 min), acima da estimativa inicial de 30 min a 2 h. Sozinha, sem as outras rodadas em paralelo, não medi. Rede e erro: nenhuma falha de rede nem falta de memória; não foi preciso reduzir blocos ou threads. A etapa de mosaico não imprime progresso, então não dá para dizer em que ponto está.

Disco (conferido em 2026-12-20): `dados\` 11 MB no total (Lagoa do Mato 5,3 MB, ES 4,7 MB). `saidas\` 2,18 GB no total, dos quais por área: `lagoa_do_mato` 977 MB (inclui `validacao_janela10km`, `validacao` e `atual`), `lagoa_do_mato_worldcover` 345 MB, `santa_maria_de_jetiba` 336 MB; o resto (cerca de 0,57 GB) são pastas `exp_*` de outros agentes. Cada par de mosaicos de Lagoa do Mato ocupa de 354 MB (validação) a 647 MB (atual); o mosaico da rodada atual é maior que o da validação para a mesma grade (323 MB contra 177 MB cada) porque foi gerado com a versão nova de `mosaico.py` (5 bandas em vez de 3, conforme `docs\bugs.md`). Total do projeto bem abaixo de 10 GB.

## O que os mapas mostram

- **Lagoa do Mato, validação:** a perda se concentra em quatro regiões, a maior no sudeste (bloco denso de talhões grandes e regulares, típico de abertura mecanizada para agricultura), outras no noroeste, no nordeste/leste e em faixas retilíneas na borda oeste. Há muitos pontos pequenos dispersos pelo centro. Faz sentido para uma área de expansão agrícola no Cerrado maranhense, e os polígonos grandes coincidem com a forma geométrica de desmatamento recente. Pontos isolados pequenos podem ser ruído ou queimada; a revocação baixa em polígonos menores que 5 ha (0,31) mostra que o detector os trata mal. Nenhum polígono foi conferido em imagem de alta resolução.
- **Lagoa do Mato, WorldCover:** praticamente idêntico ao anterior, com um pouco mais de perda no oeste e no centro.
- **Lagoa do Mato, atual:** o bloco do sudeste e os do noroeste continuam, mas muito menos perda no nordeste/leste e no centro. Plausível em parte (talhões já abertos em 2024 não contam), mas a queda total frente à validação é inesperada (ver acima).
- **Santa Maria de Jetibá:** 14 manchas pequenas e esparsas, espalhadas pelo centro do município, uma na borda sudoeste e outra no leste, a maioria dentro ou junto de imóveis (21 imóveis com indício). Faz sentido visual para um alarme esparso numa área com pouca perda anual, mas não foram verificadas.
- Os mapas PNG mostram contorno de imóveis colorido por prioridade e perda em vermelho. Imóveis grandes com sobreposição (comum no CAR) aparecem sobrepostos; a soma por imóvel (6.293,6 ha) passa da perda total em imóveis (4.209,0 ha) por causa da sobreposição, o resumo já avisa.

## Produtos extras gerados

Em cada pasta de rodada (validação e atual de Lagoa do Mato, ES): `base_atualizada.tif` e `.json`, `relatorio.html`, `relatorio_anonimo.html` (gerado com `relatorio --anonimizar`, sem código de imóvel), `imoveis_prioridade_anonimizado.csv`. No WorldCover só `relatorio.html` completo. A etapa `relatorio --anonimizar` sobrescreve `relatorio.html`, então copiei o anônimo para `relatorio_anonimo.html` e rodei `relatorio` de novo; isso vale ser corrigido na CLI (ver `docs\bugs.md`).

## Pendências e observações

- Rodada atual com 41% menos hectares que a validação: investigado, ver parágrafo "Por que a atual detecta menos". Falta só decidir se entra a época intermediária 2025.
- Os mosaicos de Lagoa do Mato (validação) foram feitos antes da correção de BUG-02 (cenas por tile) e os de Santa Maria de Jetibá e atual depois, ou durante; o coordenador disse que o mosaico segue válido. Não refiz para comparar.
- O ES tem poucos polígonos de referência e quase todos pequenos; para medir alarme falso de forma robusta é preciso mais de um município de Mata Atlântica ou mais de um ano.
- A acurácia da área toda e a do teste divergem em poucos pontos; citar o teste.
- Arquivos de scripts e logs desta execução ficaram no diretório temporário da sessão, fora do projeto.
