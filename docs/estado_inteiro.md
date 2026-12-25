# Rodar a ponte no Maranhão inteiro, em outro computador

**O estado inteiro ainda não foi rodado.** O modo foi provado no notebook com uma instalação do zero e 6 municípios baixados na hora, inclusive interrompendo e retomando, com um processo de cálculo. Com dois processos, foram 3 municípios já baixados. As estimativas de tempo e de disco para os 217 ainda não foram conferidas na prática.

O resultado **não é um mapa revisado**. A etapa `aplicar` aceita todas as manchas, como ensaio, só para medir se funciona, quanto tempo leva e quantos hectares mudariam.

## 1. O que o computador precisa

- Windows 10 ou 11, com internet.
- Memória: 16 GB ou mais é confortável. Com menos o programa roda, um município por vez.
- Disco: pelo menos **27 GB livres**.
- Nenhuma conta, senha ou serviço pago.

## 2. Instalar (uma vez)

1. Instale o Python **3.14** (o projeto não foi testado no 3.15). Em <https://www.python.org/downloads/windows/>, procure a versão 3.14 mais nova e clique em "Windows installer (64-bit)". Se aparecer a opção "Add python.exe to PATH", marque.
2. Baixe o projeto em <https://github.com/beraymundo/inovacar-radar>: botão "Code", depois "Download ZIP" (não o ZIP da Release 1.2.2, que ainda não tem este modo). Abra o ZIP, entre na pasta `inovacar-radar-main` e copie **o conteúdo dela** para uma pasta nova, `C:\inovacar`. Confira: o arquivo `pyproject.toml` tem de estar direto em `C:\inovacar`.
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

Estimativas, a partir de 17 municípios medidos no notebook. O estado inteiro não foi medido.

| | Estimativa | Conta |
|---|---|---|
| Tempo | 4 a 10 horas | Com 2 ou mais processos, manda o download: 217 x (47 s de preparo + 15 s de pausa) = 3,7 h. Com 1 processo, manda o cálculo: 217 x 88 s = 5,3 h. Se o resto do estado se parecer com os municípios maiores que medimos, perto de 10 h. O programa mostra o dobro da conta como folga, não como limite |
| Download | cerca de 7 GB (para em 15 GB) | 217 x 35 MB (médias medidas em dois grupos de municípios: 30 e 47 MB) |
| Disco | cerca de 16 GB (exige 26 GB livres) | 217 x 73 MB (35 baixados, 30 do mapa preparado, 8 de saída), com folga de 1,5 vez, mais 3 GB |

Outros textos do projeto falam em 3 a 12 horas. É a mesma tarefa, contada de outro jeito: um município por vez, no notebook, sem as pausas, com a margem de erro da amostra.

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

A maior parte dos mapas da FBDS é de imagens de 2013, mas há mapas de 2020. Com o ano errado, a ponte proporia perda anterior ao mapa. O programa infere o ano pelo arquivo de metadado que acompanha cada mapa (regra conferida com a legenda em 17 mapas). Quando não consegue, usa 2013 e marca **ASSUMIDO** na tela e no resumo.

Para corrigir um município: leia o ano na legenda, em `https://geo.fbds.org.br/MA/`, na pasta do município, subpasta `MAPAS`, arquivo `USO_DO_SOLO.jpg` ou `USO.jpg`. Crie o arquivo `dados\estado_ma\anos.csv` com uma linha `código do IBGE,ano` por município e rode o comando de novo. Só esses são refeitos. No Bloco de Notas, em Salvar como, escolha "Todos os arquivos" e digite `anos.csv`. Exemplo de linha: `2105922,2013`. O código e a marca `assumido` estão em `resumo.csv`, colunas `codigo` e `ano_fonte`.

## 8. O que trazer de volta

Da pasta `saidas\estado_ma`:

| Arquivo | O que é | Pode publicar? |
|---|---|---|
| `resumo_publicavel.md` | totais, falhas por causa, distribuição da perda, tempos e memória | sim, sem nome de município |
| `resumo.csv` | uma linha por município, com nome | não |
| `falhas.csv` | as falhas, com a mensagem | não |
| `sem_mapa.csv` | municípios sem mapa disponível | não |

Se couber, traga a pasta `saidas\estado_ma` inteira (tem a proposta de cada município e os registros de erro). Não precisa trazer `dados`, mas não a apague enquanto houver algo por refazer.
