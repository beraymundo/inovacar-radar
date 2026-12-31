# Conferência do Maranhão inteiro: validador e exatidão

**Resultado, em 31/12/2026.** As duas camadas passam no validador da Dataprev nos 217 municípios. A exatidão deu misto: contra o MapBiomas 2024, aplicar tudo sem revisão fez o F1 subir em 45 dos 124 municípios, descer em 60 e ficar sem efeito em 19. **O ganho de exatidão continua sem prova.**

O método abaixo (seções 1 e 2) foi escrito em 31/12/2026, antes dos resultados (seção 3). Repete, nos municípios do ensaio do estado (`docs/estado_inteiro.md`), duas conferências que até aqui só cobriam uma parte deles.

## 1. Validador da Dataprev

**Pergunta.** As duas camadas geradas passam no validador nos 217 municípios?

**Como.** Em cada município, o ensaio é refeito numa pasta à parte, com todas as manchas aceitas e sem revisão humana. O validador roda no mapa de partida e na versão gerada, uma camada por vez. A área retirada tem de ser a mesma do ensaio do estado (folga de 0,05 ha). Sem mancha proposta, não há versão gerada, e só o mapa de partida é validado.

**Limites.** O conjunto completo reprova na regra 2.1, porque a base é parcial. O validador confere o formato do arquivo, não se o mapa está certo.

## 2. Exatidão contra o MapBiomas 2024

**Pergunta.** Aplicar as propostas sem revisão aproxima o mapa da FBDS do MapBiomas 2024? Em nove municípios sorteados do Cerrado, o resultado foi misto (`docs/exatidao_lote.md`). Aqui são os 124 municípios do Maranhão em que o Cerrado predomina, inclusive aqueles nove.

**Método.** O mesmo de `docs/exatidao_lote.md`, sem mudança: mesmas classes, grade de 10 m, variantes, datas de corte, medidas e limiar de 0,001 no F1. A segunda régua é o WorldCover 2021.

- **Resultado principal:** em quantos municípios o F1 sobe, desce ou fica sem efeito, na variante "todas até 2024" contra o mapa original, com o MapBiomas como régua. A mediana da mudança vem junto.
- **Resultados secundários:** a variante do aceite em lote, o WorldCover, a concordância, a omissão, a comissão, e a separação entre mapas de 2013 e de 2020.
- **Controle:** nos nove municípios já medidos, "original" e "todas até 2024" têm de dar os números publicados. Se não derem, a diferença é explicada antes de publicar.

O resultado será publicado qualquer que seja.

**O que já se sabia.** O resultado dos nove municípios e o de Lagoa do Mato. No teste do script, foi visto também o de mais um município do Cerrado: sem efeito no F1.

**Limites.** O MapBiomas não é verdade de campo e usa o PRODES no treinamento: concordar nas perdas recentes é em parte circular. Os mapas têm legendas, resoluções e datas diferentes. Nenhuma mancha foi conferida em imagem.

## 3. Resultados

Rodada em 31/12/2026, num computador com Windows 11, sem falha em nenhum município.

### Validador

| | Municípios | Aprovados |
|---|---|---|
| Mapa de partida | 217 | 217 |
| Versão gerada | 179 | 179 |
| Sem mancha proposta, sem versão gerada | 38 | não se aplica |

A área retirada foi a mesma do ensaio do estado em todos (folga de 0,05 ha). Como previsto, o conjunto completo reprova na regra 2.1.

### Exatidão, nos 124 municípios

Limiar de 0,001 no F1. Na concordância, conta o sinal.

| Manchas aplicadas, até a data da régua | Régua | F1 sobe | F1 desce | Sem efeito | Concordância sobe / desce / igual | Mediana da mudança de F1 |
|---|---|---|---|---|---|---|
| **Todas, sem revisão (principal)** | MapBiomas 2024 | **45** | **60** | **19** | 92 / 27 / 5 | -0,0004 |
| Só as que o lote aceita | MapBiomas 2024 | 3 | 0 | 121 | 37 / 70 / 17 | -0,0001 |
| Todas, sem revisão | WorldCover 2021 | 31 | 63 | 30 | 76 / 43 / 5 | -0,0012 |
| Só as que o lote aceita | WorldCover 2021 | 0 | 0 | 124 | 20 / 70 / 34 | -0,00001 |

Todas, sem revisão, contra o MapBiomas 2024, pelo ano do mapa de partida:

| Mapa de partida | Municípios | F1 sobe | F1 desce | Sem efeito | Concordância sobe / desce / igual | Mediana da mudança de F1 |
|---|---|---|---|---|---|---|
| 2013 | 105 | 44 | 47 | 14 | 85 / 16 / 4 | 0,0000 |
| 2020 | 19 | 1 | 13 | 5 | 7 / 11 / 1 | -0,0020 |

### Só dentro das manchas retiradas

Conta acrescentada em 31/12/2026, depois de ver o resultado acima: não estava no método fixado antes. Usa os mesmos pixels. Pergunta: na área que a versão retira da vegetação, em quanto a régua também não vê vegetação?

| Mapas | Régua | Municípios com área retirada | Área retirada (ha) | Régua sem vegetação, na área retirada | Régua sem vegetação, no resto da vegetação do mapa |
|---|---|---|---|---|---|
| **Todos** | MapBiomas 2024 | 119 | 1.531.486 | **68,3%** | **8,4%** |
| De 2013 | MapBiomas 2024 | 101 | 1.480.888 | 68,7% | 7,4% |
| De 2020 | MapBiomas 2024 | 18 | 50.598 | 55,1% | 14,0% |
| Todos | WorldCover 2021 | 119 | 865.322 | 63,3% | 14,3% |

- **As manchas caem onde a régua também não vê vegetação** muito mais do que o resto do mapa. Em cerca de um terço da área retirada, porém, o MapBiomas ainda vê vegetação: pode ter voltado, pode ser diferença de método ou pode ser alerta que não se sustenta. Esta conta não separa.
- **Por que o F1 fica misto.** Por aritmética, retirar uma área só sobe o F1 se a parte dela sem vegetação na régua passar de `1 - F1/2`. Aqui, isso dá 60,7% na mediana, e a parte medida por município tem mediana de 61,8%: quase em cima da linha. Passa dela em 52 dos 119.
- **Nos mapas de 2020**, a parte medida tem mediana de 38,0% por município, contra um mínimo de 62,9%. Isso explica a conta do F1, não o motivo de o MapBiomas ver vegetação ali, que não investigamos.
- **Não é prova de exatidão.** MapBiomas e PRODES partem em boa parte das mesmas imagens Landsat, e nenhum dos dois é verdade de campo. A soma da área é puxada pelos municípios com mais perda.

### Leitura

- **Misto, com mais descidas que subidas.** A mediana da mudança no F1 é perto de zero (-0,0004).
- **O que melhora e o que piora.** Na mediana, a vegetação do mapa que o MapBiomas não vê (comissão) cai 4,9 pontos, e a que ele vê e o mapa não tem (omissão) sobe 2,7 pontos. É o esperado de uma ferramenta que só retira vegetação. A concordância sobe em 92 municípios (mediana de 1,1 ponto), mas ela não basta: o F1 pesa os dois lados e desce em mais municípios do que sobe.
- **Nos mapas de 2020, o F1 só sobe em 1 de 19** e desce em 13. Ver "Só dentro das manchas retiradas".
- **O aceite em lote quase não muda o mapa até 2024**, como nos nove municípios.
- **O que isto não mede.** Aqui tudo foi aceito, inclusive perdas antigas em que a vegetação pode ter voltado. O efeito da revisão por uma pessoa continua sem medida.

**Controle.** Nos nove municípios já medidos, as contagens de pixels de "original" e "todas até 2024" contra o MapBiomas são idênticas às da medida anterior (`docs/exatidao_lote.md`).

**Tempo.** A exatidão levou 37 minutos com 6 processos (pico de 2,7 GB por processo). O validador levou cerca de 52 minutos: começou com 6 processos e terminou com 3, porque a memória livre caiu para 4 GB; os interrompidos foram refeitos do zero.

## Como refazer

Depois do lote do estado (`docs/estado_inteiro.md`):

    python scripts/conferir_estado.py validador --validador <pasta>/geo-dataset-readiness/validator.py
    python scripts/conferir_estado.py exatidao

O que já terminou é pulado. `--processos` muda quantos rodam ao mesmo tempo (padrão: 2).
