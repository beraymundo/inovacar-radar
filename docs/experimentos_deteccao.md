# Experimentos de detecção: subir a revocação (2026-12-19)

Janela de 10 km de Lagoa do Mato (1001 x 1001 px), época 2024 x 2025, referência PRODES 2025 (82,8 ha na janela; 7377 px dentro da vegetação da base). Xadrez de blocos de 2500 m (o mesmo da rodada anterior): calibração = metade A, teste = metade B (63,5 ha de referência; contém o polígono de 40 ha). Os scripts dos experimentos ficam em `saidas\exp_revocacao\` (não versionados).

Ponto de partida (rodada anterior, limiares 0,35 / 0,40): teste precisão 0,964, revocação 0,439, F1 0,604.

## Diagnóstico

- Com limiares frouxos (queda de NDVI > 0,15, NDVI final < 0,60) a revocação bruta chega a 0,92, mas a precisão bruta cai a 3,5%: há muita mudança que não é PRODES (cultivo, sazonalidade, ruído). Os polígonos de referência que o método perde têm sinal fraco: mediana de queda de NDVI 0,20 a 0,28 e NDVI final 0,53 a 0,60 (polígonos de 13,9 ha, 10,6 ha, 6,1 ha, 2,5 ha), contra queda 0,45 a 0,50 e NDVI final ~0,33 nos detectados. Não é efeito da limpeza morfológica (4904 px de referência antes, 4627 depois) nem da mediana.
- Teto realista nesta janela e com mosaico sazonal: revocação em torno de 0,45 a 0,55 com precisão >= 0,85.

## Tabela de experimentos

Protocolo "A": escolher na calibração (F1 máximo ou, onde indicado, maior revocação com precisão >= piso), medir no teste. Quando o piso de precisão não foi atingível na calibração, está marcado "-". Número só de uma janela e de 83 ha de referência: diferenças de 0,02 a 0,03 são ruído.

| Experimento | Limiares escolhidos (calibração) | Teste: precisão | Teste: revocação | Teste: F1 |
|---|---|---|---|---|
| Linha de base: NDVI (queda e final), F1 máx | 0,35 / 0,40 | 0,964 | 0,439 | 0,604 |
| NDVI, piso de precisão 0,85 na calibração | 0,25 / 0,35 | 0,94 | 0,30 | 0,45 |
| NBR sozinho (dNBR, NBR final) | 0,40 / 0,05 | 0,988 | 0,395 | 0,564 |
| NDVI "OU" NBR | 0,30 0,35 0,35 0,00 | 0,986 | 0,321 | 0,484 |
| dNBR + NDVI final | 0,45 / 0,40 | 0,976 | 0,390 | 0,557 |
| NDVI e NBR juntos ("E") | sem configuração com precisão >= 0,85 | - | - | - |
| Soma dNDVI + dNBR | sem configuração com precisão >= 0,85 | - | - | - |
| NDVI, área mínima 0,5 ha | sem configuração com precisão >= 0,85 | - | - | - |
| NDVI sem abertura morfológica | 0,45 / 0,35 | 0,991 | 0,297 | 0,457 |
| NBR sem abertura morfológica | 0,45 / 0,05 | 0,973 | 0,409 | 0,576 |
| Percentil 25 (NDVI e NBR por cena) em vez da mediana (janela refeita com mosaico de 5 bandas), NDVI p25 | 0,40 / 0,40 (metades de 5 km) | 0,66 | 0,53 | 0,59 |
| Idem, NBR p25 | 0,35 / 0,10 (metades de 5 km) | 0,50 | 0,57 | 0,53 |
| Idem, NDVI p25 "OU" NBR p25 | (metades de 5 km) | 0,55 | 0,53 | 0,54 |
| **Escolhido: NDVI (0,35 / 0,40) + camada de manchas grandes pelo NBR (dNBR > 0,40, NBR final < 0,10, >= 5 ha)** | calibrado em 2 etapas | **0,955** | **0,464** | **0,625** |

Notas:
- As linhas de percentil foram medidas na primeira partição (blocos de 5 km, 2 x 2 blocos), por engano de partição do experimento; os números não são comparáveis linha a linha com o resto da tabela, mas na mesma partição a mediana ficou em precisão 0,81 e revocação 0,53 contra 0,66 e 0,53 do percentil: o percentil 25 não ajudou (piorou a precisão sem subir a revocação). O mosaico passou a gravar as 2 bandas extras mesmo assim (compatível, custo baixo), mas a detecção não as usa.
- Histerese (sementes fortes, crescimento em limiares frouxos) e suavização 3x3 ou 5x5 do NDVI não passaram do patamar da linha de base na calibração e perderam precisão no teste (precisão 0,58 a 0,64 na partição de 5 km); descartadas.
- Validação cruzada com papéis trocados (calibrar na B, medir na A): linha de base precisão 0,837 / revocação 0,756; com a camada, 0,822 / 0,779 (a revocação sobe, a precisão cai 0,015).
- Selecionando em grade ampla com piso de precisão 0,85 na calibração, o teste ficou em 0,96 / 0,463, equivalente à escolha acima; sem ganho adicional.

## Escolha e resultado

Duas camadas, calibradas só na metade de calibração:

1. Camada principal (como antes): queda de NDVI > q e NDVI final < f, abertura 3x3 e área mínima 1 ha. Grade de 30 combinações, F1 máximo.
2. Camada de manchas grandes: com a camada 1 fixa, grade de (dNBR, NBR final, área mínima de 3, 5, 8 ou 12 ha). Entra no resultado só se subir o F1 da calibração em pelo menos 0,005. Une-se à camada 1.

Medido na metade de teste: precisão 0,955, revocação 0,464, F1 0,625 (antes 0,964 / 0,439 / 0,604). Ganho de revocação de 2,5 pontos percentuais, com precisão acima de 0,85. É um ganho pequeno e dentro do que o ruído de uma janela com 83 ha de referência permite: não afirmar mais do que "pequena melhora, sem perda relevante de precisão". Meta de revocação alta não foi alcançada: o limite está no sinal (mudanças fracas e extensas não se distinguem de mudança sem relação com o PRODES), não na limpeza nem nos limiares.

Para subir mais seria preciso informação nova, não mais ajuste de limiares: série temporal (mais de duas épocas, p. ex. máscara de mudança persistente em várias cenas) ou radar Sentinel-1.

## Correções de defeitos feitas junto

BUG-06 (vetorização 8-conectada), BUG-07 (CRS métrico obrigatório em `vetorizar`), BUG-08 (CRS dos dois mosaicos conferido), BUG-01 (reflectância fora do int16 vira sem dado), BUG-02 (`max_cenas` por tile), BUG-09 (calibração sem referência: erro), BUG-10 e BUG-11 (PRODES sem coluna de ano: erro; ano nulo ignorado), BUG-12 (a acurácia usa o NBR e a área mínima da CLI) e E501 em `mosaico.py`. Os `xfail` correspondentes foram removidos.

## Série temporal mensal/bimestral (experimento de 2026-12-19, não implementado)

Hipótese: os polígonos do PRODES 2025 perdidos pelo mosaico jun-ago/2025 foram desmatados cedo no ciclo (ago-nov/2024) e em jun-ago/2025 já tinham pasto ou rebrota verde; uma série temporal acharia o solo exposto no meio do ano.

Método (mesma janela de 10 km, mesmo xadrez de 2500 m, base = mosaico jun-ago/2024 e referência PRODES 2025 da rodada anterior): 13 compostos mensais de ago/2024 a ago/2025 (mediana com máscara SCL, `mediana_mascarada`) e 6 bimestrais; cenas com nuvem de cena < 100%. Scripts e cenas em `saidas\exp_serie\` (não versionados). Regras: "pelo menos k compostos com NDVI < x e queda > y em relação à base" (k = 1 ou 2), com ou sem NDVI final jun-ago/2025 < 0,55/0,65/0,75, sozinhas ou unidas à regra atual; variantes só com os meses finais (jul/2025, ago/2025, mín. jul-ago, mai-ago). Calibração por F1 máximo em uma metade, medida na outra, nos dois sentidos.

Dados faltantes (% de pixels da janela sem nenhuma cena válida): ago-nov/2024 0%; dez/2024 74,5%; jan/2025 56,3%; fev/2025 43,4%; mar/2025 63,7%; abr/2025 4,4%; mai-ago/2025 0%. Bimestres dez-jan 40,2%, fev-mar 27,3%. A série fica cega por 4 meses na chuva, e o composto de fev/2025 tem NDVI > 1,5 em parte dos pixels (sombra de nuvem residual), sem confiabilidade.

Resultado (precisão / revocação; A->B = calibra em A, mede em B; o inverso na segunda coluna):

| Regra | A->B | B->A |
|---|---|---|
| Linha de base (NDVI 0,35/0,40, jun-ago/2025) | 0,964 / 0,439 | 0,837 / 0,756 |
| Atual (base + camada NBR) | 0,955 / 0,464 | 0,838 / 0,777 |
| Série mensal, k=2, só série | 0,773 / 0,414 | 0,514 / 0,754 |
| Série mensal, k=2, união com a atual | 0,834 / 0,470 | 0,584 / 0,777 |
| Série bimestral, k=2, só série | 0,952 / 0,417 | 0,644 / 0,647 (com piso 0,85: 0,865 / 0,615) |
| Série bimestral, k=2, união com a atual | 0,955 / 0,464 | 0,767 / 0,777 |
| Só composto de ago/2025 como final | 0,924 / 0,421 | 0,431 / 0,896 |
| Só composto de jul/2025 como final | 0,967 / 0,432 | 0,601 / 0,802 |
| Qualquer composto mai-ago/2025 (k=1) | 0,924 / 0,421 | 0,431 / 0,896 |

Conclusão: nenhuma regra atinge revocação >= 0,60 com precisão >= 0,85 nos dois sentidos, nem supera a regra atual (0,955 / 0,464 e 0,838 / 0,777). As uniões repetem a revocação da regra atual e perdem precisão; as regras só de série perdem em um dos sentidos. Com k=1 a série aceita ruído sazonal e a precisão cai a 0,43 a 0,54.

Por que a hipótese não se sustenta: a trajetória mediana do NDVI dos pixels de PRODES não detectados (2930 px de vegetação) é 0,71 (ago/2024), 0,62, 0,58, 0,67 (nov), 0,76 (dez), 0,59 (jan), 0,67 (mar), 0,64 (abr), 0,66 (mai), 0,63 (jun), 0,54 (jul), 0,43 (ago/2025), acompanhando a vegetação sem PRODES até abr/2025 (0,79 a 0,76). Não há queda precoce seguida de rebrota: o sinal é fraco e tardio (queda gradual em jul-ago/2025, perto do fim do ciclo), e os detectados caem a ~0,37 já em mai/2025. Uma série não encontra o que o solo nunca mostrou; o limite é o sinal do NDVI/NBR, não a amostragem temporal.

Custo (estimativa; o contador de rede da máquina estava contaminado pela rodada paralela do município e não serviu para medir): 92 cenas em 13 meses para a janela de 100 km², cerca de 333 s de leitura com 6 threads (os dois mosaicos sazonais da linha de base: 36 cenas, ~2 x 245 s medidos na época) e cerca de 3 a 4 MB por cena de janela (estimado), ou ~300 MB por janela de 10 km. Para o município (1513 km², ~15 janelas) seriam ~5 GB e ~1,5 h de leitura, 2,5 vezes o custo atual, sem ganho. Cenas em cache (int16 comprimido): 403 MB para a janela.

Decisão: não implementar a opção `--serie`. Para subir a revocação continua valendo o que a seção anterior apontou: informação nova (radar Sentinel-1, que não depende de nuvem e vê a perda de estrutura), não mais compostos ópticos.

## Ajuste por controle estável (`--ajuste-controle`, experimento de 2026-12-20)

Motivo: 2025 foi ano seco em Lagoa do Mato e a vegetação estável perdeu cerca de 0,13 de NDVI no mosaico (E2-03 em `docs\bugs.md`), perto do limiar de queda de 0,30. Parte da "perda" de 2025 pode ser vegetação seca.

**O que foi implementado (opção, padrão desligado; sem a opção as saídas são idênticas às de antes).** `deteccao.deslocamento_controle` calcula, em blocos de linhas (histograma de 0,0005; sem copiar a cena), a mediana de NDVI final - base no controle: vegetação nativa da base, fora do PRODES (todos os anos; opcional) e fora dos pixels com queda de NDVI acima de limiar + 0,20 (queda candidata grande; usar só o limiar tiraria o próprio controle de um ano muito seco, caso coberto em teste). `detectar_perda(deslocamento_ndvi=...)` troca a queda por `base - final + deslocamento` e, por padrão, compara com `ndvi_final_max` o NDVI final corrigido (`final - deslocamento`). Justificativa de ajustar o NDVI final também: as duas condições passam a ver a mesma imagem "de ano normal"; num ano seco, a vegetação estável com NDVI 0,68 normal aparece com 0,55 e passaria na condição de NDVI final mesmo sem queda real. O NBR (camada de manchas grandes) não é ajustado. Controle com menos de 1000 pixels desliga o ajuste (aviso). O deslocamento, o número de pixels e o aviso "ano atípico" (|deslocamento| > 0,10) vão em `limiares_usados.json` (chave `ajuste_controle`) e em `resumo.json`. Na CLI: `detectar --ajuste-controle` e `acuracia --ajuste-controle` (calibra com o NDVI final corrigido; se calibrar assim, aplicar com `detectar --ajuste-controle` também). Testes: `tests\test_ajuste_controle.py`.

**Deslocamento medido (validação 2024 x 2025):** -0,123 (controle de 11,0 milhões de pixels, fora do PRODES) e -0,127 sem excluir o PRODES: a exclusão do PRODES quase não importa, então a opção serve também onde não há PRODES. Na época atual (2024 x 2026): -0,025 (ano normal, sem aviso). O corte da cauda de queda grande puxa a mediana um pouco para cima, então o valor é, se algo, subestimado.

**Resultado na validação de Lagoa (PRODES 2025; município todo; teste = metade de xadrez de 5 km não usada na calibração).** Referência do PRODES: 6.033 ha (2.922 ha no teste).

| Variante | Limiares (queda / NDVI final) | Área detectada (ha) | Precisão (tudo) | Revocação (tudo) | F1 teste | F1 tudo |
|---|---|---|---|---|---|---|
| Atual, sem ajuste (calibrado) | 0,30 / 0,50 | 5.964 | 0,776 | 0,767 | 0,747 | 0,771 |
| Ajuste (queda e NDVI final), sem recalibrar | 0,30 / 0,50 | 5.296 | 0,845 | 0,742 | 0,764 | 0,790 |
| Ajuste só na queda, sem recalibrar | 0,30 / 0,50 | 5.311 | 0,845 | 0,743 | 0,765 | 0,791 |
| Ajuste sem PRODES no controle, sem recalibrar | 0,30 / 0,50 | 5.290 | 0,846 | 0,741 | 0,764 | 0,790 |
| Ajuste (queda e final), recalibrado | 0,20 / 0,65 | 5.776 | 0,797 | 0,763 | 0,754 | 0,779 |
| Ajuste só na queda, recalibrado | 0,20 / 0,50 | 5.700 | 0,806 | 0,761 | 0,757 | 0,783 |

Leitura: sem recalibrar, o ajuste tira 11% da área (668 ha), sobe a precisão 7 pontos e perde 2,5 pontos de revocação; o F1 de teste sobe 0,017. Recalibrando, o F1 de teste sobe só 0,007 a 0,011, e a calibração com ajuste de ambos escolheu NDVI final 0,65, a borda da grade (limitação da grade, não explorada). Diferenças desse tamanho estão dentro do que a divisão em xadrez permite (outro experimento deste documento usou isso como margem); não afirmar ganho de F1. Ajustar ou não o NDVI final dá resultado quase igual (diferença de 0,001 no F1).

**Os 814 ha "só 2025" fora do PRODES** (mesmo método de `saidas\exp_prodes2026\analise.py`: união das máscaras de validação e atual com `unir_mascaras`, polígonos rotulados "2025", "2026" ou "2025 e 2026", hectares fora do PRODES 2025 ou 2026 preliminar, no município com dado; o método reproduz o número original: 814,2 ha). Na variante com ajuste, a época atual também é ajustada (seu deslocamento, -0,025) e, na recalibrada, usa os limiares recalibrados. Referência PRODES 2025 ou 2026: 8.312 ha.

| Variante | "Só 2025" (ha) | "Só 2025" fora do PRODES (ha) | União (ha) | União fora do PRODES (ha) | Precisão da união | Revocação da união |
|---|---|---|---|---|---|---|
| Sem ajuste (produto atual) | 2.253 | 814 | 7.454 | 1.632 | 0,781 | 0,700 |
| Ajuste, sem recalibrar | 1.683 | 343 | 6.738 | 1.096 | 0,837 | 0,679 |
| Ajuste, recalibrado (queda e final) | 1.502 | 475 | 7.692 | 1.716 | 0,777 | 0,719 |
| Ajuste só na queda, recalibrado | 1.894 | 558 | 7.297 | 1.473 | 0,798 | 0,700 |

Leitura: sem recalibrar, os 814 ha caem para 343 ha (-58%), mas o conjunto "fora do PRODES" em toda a união cai menos (1.632 para 1.096 ha, -33%) e a revocação da união contra o PRODES cai 2 pontos: o ajuste tira também perda real fraca. Recalibrando, o número "só 2025 fora do PRODES" cai menos (475 a 558 ha) e a união fora do PRODES não cai (1.716 e 1.473 ha): os limiares mais frouxos, escolhidos para recuperar o F1, trazem de volta perda sem PRODES. O rótulo "só 2025" também muda quando as manchas se fundem, então o total da união é a comparação mais segura.

**Recomendação: não adotar como padrão nem refazer o produto publicado; manter como opção e como diagnóstico.**
- O deslocamento mediano e o aviso de ano atípico valem sempre como diagnóstico (custo de segundos): documentam que 2025 foi ano seco (-0,12) e 2026 não (-0,03), e sustentam a frase "parte dos 814 ha pode ser seca" com número (o ajuste sem recalibrar elimina cerca de 470 dos 814 ha, mas isso inclui perda real fraca; continua sem separar as causas).
- Como correção, o ganho depende de recalibrar, e recalibrado o ganho é pequeno e dentro do ruído. O uso defensável é outro: quando os limiares forem calibrados num ano e aplicados em outro com deslocamento diferente (aqui 2025 calibra, 2026 aplica), calibrar e aplicar ambos com `--ajuste-controle` torna os limiares transferíveis entre anos. Isso não foi validado aqui (só há um ano com PRODES consolidado na área) e deve ser testado em Santa Maria de Jetibá antes de virar padrão.
- Pendente: ampliar a grade de NDVI final (borda de 0,65), ajustar também o NBR, e testar com um segundo ano.

Arquivos do experimento (não versionados): `saidas\exp_controle\` (`exp.py`, `exp814.py`, `sem_recalibrar.json`, `recalibrado_A.json` [queda e final], `recalibrado_B.json` [só queda], `so2025_814.json`, máscaras `perda_validacao_*.tif`).
