# Rodar a ponte no Maranhão inteiro, em outro computador

**O estado inteiro ainda não foi rodado.** O modo foi provado no notebook com uma instalação do zero e 6 municípios baixados na hora, inclusive interrompendo e retomando, com um processo de cálculo. Com dois processos, foram 3 municípios já baixados. As estimativas de tempo e de disco para os 217 ainda não foram conferidas na prática.

O resultado **não é um mapa revisado**. A etapa `aplicar` aceita todas as manchas, como ensaio, só para medir se funciona, quanto tempo leva e quantos hectares mudariam.

## 1. O que o computador precisa

- Windows 10 ou 11, com internet.
- Memória: 16 GB ou mais é confortável. Com menos o programa roda, um município por vez.
- Disco: pelo menos **27 GB livres**.
- Nenhuma conta, senha ou serviço pago.

## 2. Instalar (uma vez)

1. Instale o Python 3.13 ou mais novo, de <https://www.python.org/downloads/>. Na primeira tela do instalador, marque "Add python.exe to PATH".
2. Traga a pasta do projeto: copie-a do notebook, **sem** as pastas `.venv`, `dados` e `saidas`, ou baixe o ZIP em <https://github.com/beraymundo/inovacar-radar> (botão "Code", depois "Download ZIP"). Extraia, por exemplo, em `C:\inovacar`.
3. Abra o PowerShell (menu Iniciar, digite "PowerShell") e rode, uma linha por vez:

```
cd C:\inovacar
py -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
```

A última linha baixa as bibliotecas e leva alguns minutos.

## 3. Antes de rodar

Em Configurações do Windows, Sistema, Energia, coloque "Suspender" em **Nunca** (e deixe o computador na tomada). Pause as atualizações do Windows por um dia, para ele não reiniciar no meio.

Para ver a conta sem rodar o lote:

```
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

## 5. Quanto esperar

Estimativas, a partir de 17 municípios medidos no notebook. O estado inteiro não foi medido.

| | Estimativa | Conta |
|---|---|---|
| Tempo | 4 a 8 horas | 217 x (47 s de preparo + 15 s de pausa) = 3,7 h com 2 ou mais processos; com 1, 217 x 70 s de cálculo = 4,2 h. O programa mostra o dobro como teto |
| Download | cerca de 7 GB (para em 15 GB) | 217 x 35 MB (médias medidas em dois grupos de municípios: 30 e 47 MB) |
| Disco | cerca de 16 GB (exige 26 GB livres) | 217 x 73 MB (35 baixados, 30 do mapa preparado, 8 de saída), com folga de 1,5 vez, mais 3 GB |

Os arquivos grandes do ensaio são apagados quando o município termina sem falha. Com `--manter-ensaio` eles ficam, e o disco quase dobra.

## 6. Parar e retomar

- **Parar:** clique na janela e aperte `Ctrl+C`. O que estava pela metade é descartado.
- **Retomar:** rode o mesmo comando. Os municípios prontos não são refeitos.
- Vale também depois de queda de energia, reinício ou janela fechada.
- Se o programa disser **o servidor recusou o pedido**, não insista na hora. Espere algumas horas e rode de novo.
- Se disser **falhas seguidas no preparo**, confira a internet e rode de novo.
- Falha de um município não para os outros. No fim, para tentar de novo só os que falharam:

```
.venv\Scripts\python.exe scripts\lote_ponte.py --estado --refazer-falhas --processos 1
```

## 7. O ano das imagens de cada mapa

A maior parte dos mapas da FBDS é de imagens de 2013, mas há mapas de 2020. Com o ano errado, a ponte proporia perda anterior ao mapa. O programa infere o ano pelo arquivo de metadado que acompanha cada mapa (regra conferida com a legenda em 17 mapas). Quando não consegue, usa 2013 e marca **ASSUMIDO** na tela e no resumo.

Para corrigir um município: leia o ano na legenda, em `https://geo.fbds.org.br/MA/`, na pasta do município, subpasta `MAPAS`, arquivo `USO_DO_SOLO.jpg` ou `USO.jpg`. Crie o arquivo `dados\estado_ma\anos.csv` com uma linha `código do IBGE,ano` por município e rode o comando de novo. Só esses são refeitos.

## 8. O que trazer de volta

Da pasta `saidas\estado_ma`:

| Arquivo | O que é | Pode publicar? |
|---|---|---|
| `resumo_publicavel.md` | totais, falhas por causa, distribuição da perda, tempos e memória | sim, sem nome de município |
| `resumo.csv` | uma linha por município, com nome | não |
| `falhas.csv` | as falhas, com a mensagem | não |
| `sem_mapa.csv` | municípios sem mapa disponível | não |

Se couber, traga a pasta `saidas\estado_ma` inteira (tem a proposta de cada município e os registros de erro). Não precisa trazer `dados`, mas não a apague enquanto houver algo por refazer.
