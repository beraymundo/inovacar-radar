# Conferência de pontos em imagem: método

Escrito em 01/01/2027, **antes de qualquer resposta**. Os resultados, quando houver, entram no fim deste documento, bons ou ruins.

## A pergunta

Retirar do mapa de referência as manchas propostas deixa no mapa uma parte maior de área que ainda tem vegetação? As comparações feitas até aqui usam outros mapas (`docs/exatidao_estado.md`). Esta usa uma pessoa olhando imagem de satélite, sem depender do PRODES nem do MapBiomas na hora da resposta.

## Como os pontos são sorteados

- Só na vegetação do mapa da FBDS, em dois grupos do mesmo tamanho: **dentro das manchas propostas** e **no resto da vegetação do mapa**. Em cada grupo, todo lugar tem a mesma chance por área.
- Num estado, o município de cada ponto também é sorteado, com peso pela área do grupo.
- A semente do sorteio é fixa (20270101), e o sorteio é feito uma vez. Um primeiro sorteio de teste em Lagoa do Mato foi descartado antes de qualquer resposta, porque deixava cair pontos fora da vegetação do mapa.

## Como a pessoa responde

- A página (`scripts/amostra_pontos_ponte.py servir`) mostra a imagem Sentinel-2 com um alvo no centro e pergunta se há vegetação natural ali hoje: sim, não ou não dá para saber.
- A página **não diz o grupo do ponto nem mostra o contorno da mancha**, e a ordem é embaralhada. Parar antes do fim ainda deixa uma amostra sorteada.
- Mata, cerrado e campo natural contam como vegetação. Lavoura, pasto plantado, solo aberto, estrada e construção, não.

## O que é calculado

1. Em cada grupo, a parte dos pontos com vegetação, sem contar os "não dá para saber", com intervalo de 95% (Wilson).
2. No mapa de partida, a média dos dois grupos com a área de cada um como peso.
3. No mapa sem as manchas, o valor do grupo "resto".
4. A diferença entre 3 e 2, com intervalo de 95%. Se o intervalo incluir zero, o resultado é "não dá para afirmar".

Publicamos também quantos pontos ficaram em "não dá para saber" e quantos não tinham imagem.

## Limites

- Mede só uma coisa: quanto da vegetação **que o mapa mostra** aparece como vegetação na imagem. Não mede vegetação que falta no mapa.
- Imagem de 10 m não separa bem campo natural de pasto, nem cerrado ralo na seca de área aberta. Não é visita a campo.
- As manchas entram como no ensaio, sem revisão humana.
- Quem responde e a experiência dessa pessoa são declarados junto do resultado. Resposta do autor do projeto não é resposta de analista do CAR nem conferência independente.
