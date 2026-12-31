# Conferência do Maranhão inteiro: validador e exatidão

Método escrito em 31/12/2026, antes dos resultados. Repete, nos municípios do ensaio do estado (`docs/estado_inteiro.md`), duas conferências que até aqui só cobriam uma parte deles.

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

## Como refazer

Depois do lote do estado (`docs/estado_inteiro.md`):

    python scripts/conferir_estado.py validador --validador <pasta>/geo-dataset-readiness/validator.py
    python scripts/conferir_estado.py exatidao

O que já terminou é pulado. `--processos` muda quantos rodam ao mesmo tempo (padrão: 2).
