# A ponte no Maranhão inteiro

> **Correção em andamento (26/12/2026):** 14 dos 217 mapas foram tratados como de 2013, mas a legenda diz 2020. Neles, a perda registrada inclui anos anteriores ao mapa. Eles somam 105 mil dos 1,79 milhão de hectares publicados; o total certo é menor. A regra foi corrigida, e o estado está sendo refeito.

Em 26/12/2026 a ponte rodou nos **217 municípios do Maranhão**, um a um. Os números abaixo são da segunda rodada, com o programa da versão 1.3.1. Este documento traz o resultado, os limites e como repetir.

**Não é um mapa revisado.** A etapa `aplicar` aceitou todas as manchas, como ensaio, só para medir se funciona, quanto tempo leva e quantos hectares mudariam.

## Resultado

| | |
|---|---|
| Municípios | 217 de 217, sem falha |
| Tempo de relógio | 2 h 20 min, com downloads e pausas (a primeira rodada, da 1.3.0, levou 2 h 39 min) |
| Computador | servidor gratuito do GitHub: 4 núcleos, 16 GB, 3 cálculos ao mesmo tempo |
| Maior pico de memória de um processo | 3,1 GB |
| `propor` + `aplicar`, por município | mediana de 10 s (14,5 s entre os 179 com alguma mancha); máximo de 7 min 43 s |
| Manchas propostas (PRODES, inclusive o preliminar de 2026, e DETER) | 206.464, somando 1,98 milhão de ha |
| Área aceita x área retirada do mapa | diferença de no máximo 0,006% em cada município |
| Mapas com imagens de 2013 / de 2020 | 119 / 98 |

**Perda registrada:** a parte da vegetação do mapa que tem registro no PRODES consolidado, do ano seguinte ao do mapa até 2025, em manchas de 1 ha ou mais. É cálculo nosso sobre dados da FBDS e do INPE.

| Recorte | Municípios | 1º quartil | Mediana | 3º quartil | Máximo | Perda (ha) | Vegetação do mapa (ha) |
|---|---|---|---|---|---|---|---|
| Todos | 217 | 0,14% | 3,12% | 12,40% | 29,27% | 1.791.593 | 19.420.861 |
| Cerrado | 124 | 4,73% | 10,47% | 16,66% | 29,27% | 1.738.043 | 13.939.349 |
| Amazônia | 93 | 0,00% | 0,12% | 0,60% | 4,64% | 53.550 | 5.481.512 |

Em 38 municípios não houve nenhuma mancha a propor. O bioma é o que ocupa a maior parte de cada município.

### O que falhou na primeira rodada e foi corrigido

Na primeira rodada, 215 municípios terminaram e 2 falharam:

- **Um município mudou de nome**, e o site da FBDS guarda o mapa com o nome antigo. O YAML agora aceita `pasta_fbds`.
- **Um município foi barrado pela checagem de área do `aplicar`.** A biblioteca geométrica devolvia inteira uma feição de 0,4 ha que as manchas cobriam por completo. Nada errado foi gravado. A conta agora é refeita por outro caminho quando não fecha.

Depois das correções, os 217 foram refeitos do zero, e nenhum falhou. A perda registrada saiu igual nos 217. As propostas mudaram em 44 municípios da Amazônia (745 manchas e 7,9 mil ha a mais), porque a segunda rodada já inclui o DETER desse bioma.

### Conferência com o que já tinha rodado no notebook

Dos 17 municípios medidos antes, 14 deram os mesmos números. Em dois, a perda registrada é a mesma, e apareceu um alerta novo entre as propostas. No outro, a primeira medida tinha usado o ano de 2013 para um mapa de 2020; o valor corrigido, publicado em `docs/amostra_municipios.md`, é igual ao desta rodada.

### Limites

- São 217 resultados separados, não um mapa único do estado. Alerta cortado por divisa perde os pedaços menores que 1 ha (`docs/regiao_contigua.md`).
- Nenhuma mancha foi conferida em imagem, e o tempo de revisão humana não foi medido.
- O ano das imagens foi inferido do metadado de cada mapa, por uma regra conferida com a legenda em 17 deles.
- **A regra errou em 14 mapas deste lote.** Dos 119 lidos como 2013, 14 foram refeitos em março de 2023 e a legenda diz 2020 (conferidos os 14 depois da rodada; os outros 105 não têm esse sinal). Neles, todos de Cerrado, a perda registrada e as propostas incluem anos anteriores ao mapa: somam 104.925 ha de perda registrada (5,9% do total) e 21.200 manchas propostas. Os números acima ainda não foram refeitos.
- Na Amazônia o PRODES só registra o primeiro corte de floresta: zero não quer dizer que não houve perda. E 98 mapas são de 2020, com menos anos de perda acumulada. Por isso Cerrado e Amazônia não se comparam.
- Em 51 municípios (11 de Cerrado e 40 da Amazônia), o INPE não tinha alerta do DETER na área e no período consultados. Isso não muda a perda registrada, que usa só o PRODES consolidado.
- O PRODES não informa se houve autorização nem se a vegetação voltou.
- O validador da Dataprev não foi rodado nos 217.

## Outro estado

A opção `--uf` roda o mesmo lote em outro estado com mapa na FBDS (`--uf TO`, por exemplo); o padrão é `MA`. As pastas passam a ser `dados/estado_<uf>` e `saidas/estado_<uf>`. No GitHub, preencha o campo `uf` do fluxo **Estado inteiro**.

- **O ano das imagens não vale de um estado para outro.** No Piauí, o padrão de metadado que no Maranhão indica 2020 aparece em um mapa que a legenda data de 2021, e há mapas de 2019. Fora do Maranhão, o programa só usa o ano conferido com a legenda no próprio estado ou informado em `dados/estado_<uf>/anos.csv`. O município sem isso não roda: aparece como `sem_ano` na tela e no resumo, sem parar o lote.
- **Tocantins:** as legendas dos 139 mapas foram lidas em 26/12/2026. A regra, com a exceção dos mapas refeitos em março de 2023 (são de 2020), deu o ano da legenda nos 138 em que o metadado permite ler: 97 de 2013 e 41 de 2020. O que sobra é de 2013 pela legenda e precisa de `anos.csv`.
- Só o Cerrado e a Amazônia rodam. Município com a maior parte em outro bioma é listado como não rodado, com o motivo.
- No GitHub não há `anos.csv`: os `sem_ano` ficam de fora.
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

Medido no servidor do GitHub (4 núcleos, 3 cálculos ao mesmo tempo): 2 h 20 min e 2 h 39 min, em duas rodadas. Num computador comum, depende da internet e do número de núcleos; reserve o dia.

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

A maior parte dos mapas da FBDS é de imagens de 2013, mas há mapas de 2020. Com o ano errado, a ponte proporia perda anterior ao mapa. O programa infere o ano pelo arquivo de metadado que acompanha cada mapa (regra conferida com a legenda nos 217 mapas do Maranhão). Quando não consegue, usa 2013 e marca **ASSUMIDO** na tela e no resumo.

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
