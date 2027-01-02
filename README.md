# InovaCAR: radar de mapa desatualizado

**Leva os alertas oficiais ao mapa de referência do CAR.** Código aberto para o Desafio 2 do InovaCAR (Enap, MGI, FBDS). É um protótipo, ainda não testado por um estado.

Página do projeto: <https://beraymundo.github.io/inovacar-radar/>

## O problema

O Cadastro Ambiental Rural (CAR) é o registro ambiental dos imóveis rurais. Para conferir o que o produtor declarou, o Sicar (o sistema do CAR) compara o cadastro com um **mapa de referência** da vegetação. Esse mapa envelhece: onde a vegetação foi derrubada depois das imagens usadas, ele continua mostrando vegetação. O INPE publica onde houve perda (o PRODES, mapeamento anual, e o DETER, alertas), mas levar essa informação ao mapa de referência ainda exige trabalho técnico.

## Como a ponte funciona

A ponte (`inovacar ponte`) faz esse caminho em quatro passos:

1. **Propor**: junta o PRODES, o DETER e, se houver, os indícios do radar deste projeto numa lista de mudanças, sem contar a mesma área duas vezes.
2. **Revisar**: mostra cada mudança a uma pessoa, numa página que abre no navegador, sem internet nem servidor, com fonte, data e, quando houver, imagens recentes. Ela aceita ou recusa.
3. **Aplicar**: gera uma nova versão do mapa (arquivo aberto GeoPackage), em que a área aceita sai da vegetação e entra na área antropizada. O arquivo original não é alterado.
4. **Desfazer**: volta à versão anterior.

![Demonstração: cartão da página de revisão, com imagens de 2024 e 2026 lado a lado](site/revisao-demo.jpg)

*Demonstração: um cartão da página de revisão, com o contorno desligado. Contém dados Copernicus Sentinel modificados (2024 e 2026); PRODES e DETER: INPE (CC BY-SA 4.0).*

## O que ela não faz

- **Não diz se houve irregularidade.** Cada mudança é um indício de perda para conferência, e não separa o que foi autorizado do que não foi. A decisão é do órgão ambiental.
- **Não decide sozinha.** Nada entra no mapa sem uma pessoa aceitar.
- **Não detecta regeneração.** Só retira vegetação. Como o PRODES não retira uma área quando a vegetação volta, perdas sem registro nos últimos 2 anos recebem aviso e ficam fora do aceite em lote da página.
- **Não sabemos se o Sicar usa os mapas dos exemplos.** São mapas públicos, para demonstrar o caminho com dados reais; o estado pode usar o seu.
- **O ganho de exatidão não está provado, e o tempo de revisão de uma analista não foi medido.** Num teste em Lagoa do Mato, aplicar sem revisão todas as propostas do PRODES até 2024 não aproximou o mapa do MapBiomas 2024 (F1 de 0,843 para 0,841). Nos 124 municípios do Maranhão em que o Cerrado predomina, o resultado foi misto: o F1 subiu em 45, desceu em 60 e não teve efeito em 19. Na área retirada, o MapBiomas também não vê vegetação em 68%, contra 8% no resto do mapa; os dois usam em boa parte as mesmas imagens, e isso não é prova ([docs/exatidao_estado.md](docs/exatidao_estado.md)). Aplicar só o que o aceite em lote permite até 2024 quase não mudou o mapa ([docs/exatidao_lote.md](docs/exatidao_lote.md)).

## Exemplo: Lagoa do Mato (MA)

Município escolhido por ter muita mudança, portanto não é uma amostra típica. No mapa público da FBDS, feito com imagens de 2013, **cerca de 17,4 mil ha (16,6%) da vegetação têm perda registrada no PRODES/INPE de 2014 a 2025**, em manchas de 1 ha ou mais (consulta de 23/12/2026). O PRODES não retira o polígono onde a vegetação voltou, e não sabemos se o Sicar usa este mapa.

As imagens da demonstração são de 2024 e 2026: nas perdas mais antigas, as duas mostram apenas o estado recente. Com `scripts/imagens_ponte.py`, a imagem "antes" passa a ser do ano anterior à perda, a partir de 2018.

As duas camadas geradas passam no validador de bases publicado pela Dataprev, conferido no Maranhão inteiro ([docs/exatidao_estado.md](docs/exatidao_estado.md)) e em 28 municípios de outros cinco estados. A base é parcial: uma base completa depende das demais camadas do estado, que são copiadas sem alteração.

## Fora do exemplo: 12 municípios sorteados

Em 24/12/2026, a ponte rodou também em **12 municípios do Maranhão escolhidos por sorteio**, com o método fixado antes. O teste achou defeitos da versão 1.1.0, corrigidos na 1.1.1, e hoje os 12 rodam. A perda registrada no PRODES de 2014 a 2025 foi de 0% a 25,8% da vegetação do mapa, com mediana de 9,6%: Lagoa do Mato fica acima da maioria. Detalhes em [docs/amostra_municipios.md](docs/amostra_municipios.md).

Depois, a ponte rodou em **seis municípios vizinhos**: Lagoa do Mato e os cinco que fazem divisa com ela, um a um e como uma área só, de 1,08 milhão de hectares. A versão 1.2.1 falhou em um deles e na área unida; a 1.2.2 corrige o defeito, e todos rodam. A soma dos municípios fica 21,6 ha (0,02%) abaixo da área unida, porque o pedaço de um alerta cortado pela divisa é descartado quando tem menos de 1 ha. Detalhes em [docs/regiao_contigua.md](docs/regiao_contigua.md).

Num notebook, `propor` e `aplicar` somados levaram de segundos a 7 minutos por município, e cerca de 18 minutos na área unida, sem contar os downloads e a revisão humana. Na Amazônia, o PRODES só registra o primeiro corte: zero ali não quer dizer que não houve perda.

## Estados inteiros: Maranhão, Tocantins, Goiás, Piauí e Mato Grosso do Sul; e uma amostra do Pampa

De 26 a 28/12/2026, a ponte rodou nos **217 municípios do Maranhão**, um a um, em menos de 3 horas num servidor gratuito do GitHub (4 núcleos), com os downloads. As rodadas acharam defeitos no programa, corrigidos e contados no documento. O estado foi refeito com o programa corrigido, e os números abaixo são dessa última rodada.

- A perda registrada no PRODES depois da data de cada mapa soma cerca de **1,7 milhão de hectares, em 19,4 milhões de hectares de vegetação dos mapas**. Por município, vai de 0% a 29,3%, com mediana de 2,2% (10,3% no Cerrado e 0,1% na Amazônia, onde o PRODES só registra o primeiro corte). Os mapas são de 2013 ou de 2020, então os períodos somados não são iguais, e o PRODES não retira a área onde a vegetação voltou.
- **No Tocantins, os 139 municípios também rodaram** (27/12/2026): cerca de 1,5 milhão de hectares com perda registrada, em 16,9 milhões de hectares de vegetação dos mapas, com mediana de 8,9% por município.
- **Em Goiás rodaram os 246 municípios**: 242 em 28/12/2026, com mediana de 3,2%, e os 4 de Mata Atlântica em 01/01/2027.
- **Fora do Cerrado e da Amazônia** (31/12/2026): no Piauí rodaram 223 dos 224 municípios, 116 deles na Caatinga (mediana de 1,2% nesses e de 3,4% nos 107 de Cerrado). Em Mato Grosso do Sul, 77 dos 79: 51 no Cerrado, 23 na Mata Atlântica e 3 no Pantanal; os outros 2 não têm mapa. No Rio Grande do Sul, 10 municípios do Pampa, sorteados (01/01/2027). São **912 municípios em seis estados, nos seis biomas**.
- Em cada município conta só o PRODES do bioma que ocupa a maior parte dele. Nos de divisa entre biomas, a perda no outro fica de fora e está medida à parte no documento.
- Em 21 dos 705 municípios rodados até 28/12, o mapa cobre menos de 95% do limite atual; ali, a perda vale só para a parte mapeada.
- **O gargalo é a revisão, não o computador.** No Maranhão são 197.413 manchas, e 78% são de perda antiga, que pede conferência uma a uma. Mas 4.016 delas (2%) somam metade da área: dá para começar pelas maiores.
- Foi um **ensaio**: o programa aceitou todas as propostas, sem revisão humana, só para medir. Nenhum mapa dos seis estados foi revisado, e são resultados separados por município, não um mapa único.

Resultado, limites e como repetir de graça: [docs/estado_inteiro.md](docs/estado_inteiro.md).

## Instalação

Requer **Python 3.13 ou mais novo** e internet (os dados e as imagens vêm de fontes abertas). Tempos medidos em clone limpo (20/12/2026): instalar, 3 a 4 minutos; baixar os dados de Lagoa do Mato, cerca de 2 minutos; rodar o radar numa janela de 5 km, cerca de 3 minutos. A ponte levou de segundos a 11 minutos por município nos cinco primeiros estados; o radar, opcional, leva algumas horas no município inteiro.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # Windows
# .venv/bin/python -m pip install -e ".[dev]"     # Linux e macOS
```

## Rodar a ponte do zero

Depois de instalar (acima) e ativar o ambiente (`.venv\Scripts\activate` no Windows; `source .venv/bin/activate` no Linux e macOS). O pacote `.whl` anexado à Release traz só o programa, sem `scripts/` nem `config/`: para estes passos, use o repositório clonado (ou o código-fonte da Release).

Primeira parte, até a página de revisão:

```bash
# baixa o limite, o mapa de referência, o PRODES e o DETER e monta a base
python scripts/preparar_ponte.py --config config/lagoa_do_mato.yaml

inovacar ponte propor  --config config/lagoa_do_mato.yaml

# imagens de antes e depois das 100 maiores manchas (cerca de 3 minutos)
python scripts/imagens_ponte.py --config config/lagoa_do_mato.yaml

inovacar ponte revisar --config config/lagoa_do_mato.yaml     # abra saidas/lagoa_do_mato/ponte/revisao.html
```

**Agora decida na página, use "Exportar decisões (CSV)" e copie o `decisoes.csv` da pasta Downloads para a raiz do projeto.** Se já houver outro arquivo com esse nome em Downloads, o navegador grava o novo como `decisoes (1).csv` ou parecido: confira o nome e a data antes de copiar.

Segunda parte:

```bash
inovacar ponte revisar --config config/lagoa_do_mato.yaml --decisoes decisoes.csv
inovacar ponte aplicar --config config/lagoa_do_mato.yaml
inovacar ponte desfazer --config config/lagoa_do_mato.yaml    # se precisar voltar
```

No PowerShell, sem ativar o ambiente, use `.venv\Scripts\python.exe` no lugar de `python` e `.venv\Scripts\inovacar.exe` no lugar de `inovacar`, por exemplo:

```powershell
.venv\Scripts\python.exe scripts\preparar_ponte.py --config config\lagoa_do_mato.yaml
.venv\Scripts\inovacar.exe ponte propor --config config\lagoa_do_mato.yaml
```

O `propor` mostra o total das manchas (PRODES inclusive o preliminar, DETER e radar) e, numa linha à parte, só o PRODES consolidado. Essa segunda linha é a que corresponde aos 17,4 mil ha e 16,6% do exemplo acima; o total é maior. Para outro município, parta de `config/modelo_ponte.yaml`.

O radar (seção seguinte) é opcional: sem ele, a ponte roda só com as fontes oficiais. O `scripts/imagens_ponte.py` baixa só os recortes das maiores manchas; sem ele, os cartões ficam sem imagem. As demais também ficam, inclusive a maioria das perdas antigas, que pedem conferência uma a uma (`--n` aumenta o número). Guia completo, com o formato de saída e todos os limites: [docs/ponte.md](docs/ponte.md).

## O radar: indícios próprios por satélite (complemento)

O radar compara imagens Sentinel-2 recentes com uma base de vegetação nativa (MapBiomas 2024) e marca indícios de perda que podem não estar nas fontes oficiais. Também cruza os indícios com os imóveis do CAR e entrega à equipe estadual uma lista priorizada de imóveis para análise e a base de vegetação atualizada em raster. Mudança vista por satélite não prova irregularidade: pode haver supressão autorizada. A lista serve para priorizar a análise, não para acusar.

### Como o radar funciona

1. **Mosaico sem nuvem**: junta as imagens Sentinel-2 de uma estação seca, descarta pixels com nuvem e fica com a mediana.
2. **Detecção de indícios de perda**: compara mosaicos da mesma estação em anos diferentes, dentro da vegetação nativa da base de referência (MapBiomas 2024, sem o que o PRODES de anos anteriores já marcou). Duas camadas unidas: queda de NDVI (qualquer mancha de 1 ha ou mais) e queda de NBR (só manchas de 12 ha ou mais).
3. **União das épocas**: o produto une as detecções 2024 x 2025 e 2024 x 2026, e cada mancha guarda a época em que apareceu.
4. **Cruzamento com o CAR**: soma os hectares de indício por imóvel, sem contar duas vezes onde os imóveis se sobrepõem.
5. **Saídas**: tabela priorizada (CSV), camadas (GeoPackage), base de vegetação atualizada (GeoTIFF COG) e mapa interativo (HTML).
   Cada etapa da CLI também acrescenta (tempo, pico de memória, km², cenas, versão, argumentos) a `execucao.json` na pasta da época.
6. **Concordância com o PRODES/INPE**: limiares ajustados numa metade da área (xadrez de blocos de 5 km) e concordância medida na outra.

Tudo com dados abertos e bibliotecas de código aberto, sem serviço pago. Para usar em outro município, crie um arquivo em `config/` (na ponte, a partir de `config/modelo_ponte.yaml`); na ponte, o ano das imagens do mapa precisa ser informado e o programa não o confere. Método completo em `docs/metodologia.md`.

### Resultados do radar (rodadas de 20/12/2026)

- **Lagoa do Mato (MA), Cerrado, produto** (base MapBiomas 2024 contra 2025 e 2026): 7.454 ha com indício de perda de vegetação nativa em 419 manchas, 5.586 ha dentro de imóveis do CAR; 382 imóveis na fila de análise, 129 de prioridade alta; 3,4% da vegetação nativa da base com indício.
- **Concordância com o PRODES/INPE, validação** (detecção 2024 x 2025, metade do município não usada no ajuste): precisão 0,75, revocação 0,74, F1 0,75. Sem os dois maiores polígonos do PRODES: F1 0,72. Por tamanho da mancha do PRODES, na mesma metade: revocação 0,35 abaixo de 5 ha e 0,81 acima de 50 ha (na área toda: 0,31 e 0,83).
- **Concordância do produto** com o PRODES 2025 mais o PRODES 2026 **preliminar** (município todo, incluindo a metade usada no ajuste dos limiares contra o PRODES 2025; o PRODES 2026 não entrou na calibração): precisão 0,78, revocação 0,70, F1 0,74.
- **Santa Maria de Jetibá (ES), Mata Atlântica**, mesmos limiares, sem recalibrar: 25 ha com indício em 14 manchas; concordância baixa com o PRODES/INPE (F1 0,22), medida numa referência pequena (41,6 ha, quase toda em manchas menores que 5 ha). Outro bioma pede limiares próprios.
- **Itanhangá (MT), Amazônia: não funcionou.** F1 0,00 contra o PRODES/INPE com os mesmos limiares e 0,07 na metade de teste depois de recalibrar: a vegetação caiu entre agosto e outubro e já estava verde no inverno seguinte. Não use nesse bioma sem validação local (`docs/resultados.md`).

**A ponte contra outro mapa (24/12/2026).** Em Lagoa do Mato, aplicar sem revisão todas as propostas do PRODES até 2024 quase não mudou a concordância do mapa inteiro com o MapBiomas 2024 (F1 de 0,843 para 0,841). Nas perdas de 2023 e 2024 os dois concordam em 81% da área; nas anteriores, o MapBiomas vê vegetação em mais da metade. O MapBiomas não é verdade de campo nem independente do PRODES. Detalhes em `docs/resultados.md`.

O PRODES não é verdade de campo, e nenhuma mancha foi conferida em campo. Indício de perda não prova irregularidade.

### Baixar os dados (antes de qualquer `executar`)

Os dados não vêm no repositório. Baixe-os uma vez por área (cerca de 2 minutos para Lagoa do Mato); sem isso a CLI para com a mensagem "faltam os dados de <area>":

```bash
python -m inovacar.fontes --codigo-ibge 2105922 --uf MA --bioma cerrado --saida dados/lagoa_do_mato
```

### Fluxo rápido (janela de 5 km, ~10 min)

Do clone limpo ao produto completo numa janela de 5 km no centro de Lagoa do Mato. Tempos medidos em 20/12/2026: instalar cerca de 2,5 min, dados cerca de 2 min, cada `executar` cerca de 2 min, os demais comandos 4 a 6 s. Numa janela pequena não sobra metade do município para validar: a CLI avisa e mostra a concordância da área toda, que foi usada na calibração.

```bash
# 1. fontes (uma vez por área)
python -m inovacar.fontes --codigo-ibge 2105922 --uf MA --bioma cerrado --saida dados/lagoa_do_mato
# 2. época de validação, calibrando os limiares
inovacar executar --config config/lagoa_do_mato.yaml --epoca validacao --calibrar --janela-km 5
# 3. época atual, com os limiares calibrados (sem recalibrar)
inovacar executar --config config/lagoa_do_mato.yaml --epoca atual \
    --limiares saidas/lagoa_do_mato/validacao/limiares.json --janela-km 5
# 4. une as duas épocas no produto e gera as saídas (versão interna)
inovacar unir      --config config/lagoa_do_mato.yaml
inovacar cruzar    --config config/lagoa_do_mato.yaml --epoca produto
inovacar base      --config config/lagoa_do_mato.yaml --epoca produto
inovacar mapa      --config config/lagoa_do_mato.yaml --epoca produto
inovacar relatorio --config config/lagoa_do_mato.yaml --epoca produto
# 5. versão anonimizada (sem código de imóvel; não aceita --com-autorizacoes)
inovacar mapa      --config config/lagoa_do_mato.yaml --epoca produto --anonimizar
inovacar relatorio --config config/lagoa_do_mato.yaml --epoca produto --anonimizar
# 6. amostra para rotulagem manual
inovacar amostrar  --config config/lagoa_do_mato.yaml --epoca produto
```

A pasta `produto` não tem imagens próprias, então o `amostrar` nela avisa "Sem imagens (rgb ou mosaico): PNGs não gerados" e grava só a tabela de pontos. Para os PNGs antes/depois, rode o `executar` dos passos 2 e 3 com `--com-rgb` (gera `rgb_base.tif` e `rgb_final.tif`) e use `amostrar --epoca atual` (ou `validacao`), que têm as imagens. Opcional: `inovacar autorizacoes --config ... --epoca produto` e, depois, `mapa`/`relatorio` com `--com-autorizacoes` (só na versão interna; a versão `--anonimizar` recusa a combinação).

### Uso

Cada área tem um arquivo em `config/<area>.yaml` (nome, UF, código IBGE, EPSG métrico, caminhos dos dados, períodos das épocas, classes de vegetação nativa e ano do PRODES). Os dados ficam em `dados/<area>/` e as saídas em `saidas/<area>/<epoca>/`.

```bash
inovacar executar --config config/lagoa_do_mato.yaml --epoca validacao --calibrar   # tudo em sequência, calibrando
inovacar executar --config config/santa_maria_de_jetiba.yaml --epoca validacao \
    --limiares saidas/lagoa_do_mato/validacao/limiares.json   # outra área, sem recalibrar
```

Produto atual (união das épocas `validacao`, 2024 x 2025, e `atual`, 2024 x 2026), em `saidas/<area>/produto/`:

```bash
inovacar executar --config config/lagoa_do_mato.yaml --epoca atual \
    --limiares saidas/lagoa_do_mato/validacao/limiares.json   # 2024 x 2026, sem recalibrar
inovacar unir     --config config/lagoa_do_mato.yaml        # une validacao e atual (padrão de --epocas)
inovacar cruzar   --config config/lagoa_do_mato.yaml --epoca produto
inovacar base     --config config/lagoa_do_mato.yaml --epoca produto
inovacar mapa     --config config/lagoa_do_mato.yaml --epoca produto --anonimizar
inovacar relatorio --config config/lagoa_do_mato.yaml --epoca produto --anonimizar
```

Etapas separadas (todas aceitam `--config` e `--epoca validacao|atual|produto`):

| Comando | O que faz | Saídas |
|---|---|---|
| `mosaico` | busca Sentinel-2 no Earth Search, mascara pelo SCL e grava a mediana das duas épocas | `mosaico_base.tif`, `mosaico_final.tif` (COG) e `.json` com o relatório |
| `acuracia` | calibra os limiares em metade da área (xadrez de blocos) e mede precisão, revocação e F1 contra o PRODES na outra metade | `acuracia.json`, `limiares.json` |
| `rgb` | mosaicos em cor natural (antes e depois), com o mesmo estiramento, para o mapa | `rgb_base.tif`, `rgb_final.tif` |
| `detectar` | indícios de perda de vegetação nativa: camada NDVI (área mínima de 1 ha) unida à camada NBR (manchas de 12 ha ou mais, se calibrada); usa `limiares.json` se existir | `perda.gpkg`, `perda.tif`, `limiares_usados.json` |
| `unir` | une as detecções de várias épocas (padrão: `validacao` e `atual`; outras com `--epocas`) num produto, com a época de detecção de cada mancha; pasta de saída `produto` (ou `--saida-epoca`) | `perda.gpkg`, `perda.tif`, `uniao.json`, `limiares_usados.json` |
| `cruzar` | hectares de indício por imóvel do CAR, sem contar duas vezes no total | `imoveis_prioridade.csv`, `.gpkg`, `resumo.json` |
| `base` | base de vegetação atualizada (base menos os indícios) e índice de defasagem | `base_atualizada.tif` (COG), `base_atualizada.json` |
| `mapa` | mapa interativo e figura; com `--anonimizar`, sem código nem contorno de imóvel (só os polígonos de indício) | `mapa.html` e `mapa.png`; com `--anonimizar`, `mapa_anonimo.html` e `mapa_anonimo.png` |
| `relatorio` | relatório HTML da rodada; com `--anonimizar`, sem código de imóvel, com a área do imóvel em faixas (<100, 100-500, 500-1000, >1000 ha) e sem o percentual de perda | `relatorio.html`; com `--anonimizar`, `relatorio_anonimo.html` e `imoveis_prioridade_anonimizado.csv` |
| `amostrar` | sorteia pontos estratificados (indício de perda, vegetação estável, outros; tamanhos com `--n-perda`, `--n-estavel`, `--n-outros`, `--semente`) e gera imagens antes/depois para rotular à mão | `amostra/pontos.csv`, `amostra/pontos_estratos.json`, `amostra/png/` |
| `acuracia-pontos` | lê o CSV rotulado (`--rotulos`, coluna `rotulo`: perda, sem_perda ou incerto) e calcula a exatidão ajustada por área (estimador de Olofsson et al., 2014) | `acuracia_pontos.json` |
| `autorizacoes` | cruza cada polígono de indício com as autorizações de supressão do Sinaflor/Ibama (baixa em `dados/<area>/autorizacoes.gpkg` se faltar; `--baixar-autorizacoes` força). Classes: com autorização registrada (>= 80% coberto por autorização vigente), parcial / a conferir (10% a 80% ou sem data), sem autorização encontrada nas bases consultadas (< 10%). Depois, `mapa`, `relatorio` e `executar` com `--com-autorizacoes` mostram a classe (sem essa flag nada muda) | `perda_autorizacao.gpkg`, `autorizacoes_resumo.json`, colunas `ha_*` na fila |
| `executar` | `mosaico`, (`rgb` com `--com-rgb`), (`acuracia` com `--calibrar`), `detectar`, `cruzar`, `mapa`, `base` e `relatorio` em sequência | as de cada etapa |

Os limiares só são calibrados com `acuracia` (ou `executar --calibrar`), em duas etapas: limiares de NDVI e, com eles fixos, a camada NBR de manchas grandes, que só entra se melhorar o F1 da calibração. `--limiares arquivo.json` aplica limiares de outra área ou época sem recalibrar (com `acuracia`, grava `acuracia_sem_recalibrar.json`), e `limiares_usados.json` registra o que foi usado. A concordância é medida só dentro do município e onde há dado, e o PRODES de anos anteriores ao de referência sai da máscara de vegetação. Uma amostra de 100 pontos (`amostrar`, `acuracia-pontos`) foi rotulada às cegas por um agente de IA olhando o Sentinel-2 de 10 m: rotulador único, não é verdade de campo nem referência independente. Resultados e ressalvas em `docs/resultados.md`.

**Sobre a anonimização.** `--anonimizar` troca o código do imóvel por "Imovel NN", tira o contorno dos imóveis do mapa, troca a área do imóvel por faixa e omite o percentual de perda (com os hectares de perda ele permitiria recalcular a área). Isso **reduz, mas não elimina, o risco de reidentificação**: os polígonos de indício de perda são públicos (têm o mesmo caráter dos do PRODES) e podem ser cruzados com o Sicar para achar o imóvel. Trate os arquivos anonimizados como de circulação restrita se o risco importar. As tabelas não anonimizadas (`imoveis_prioridade.csv`) trazem o código do imóvel, dado público do Sicar, e nunca nome ou CPF.

Opções úteis: `--janela-km 10` (testa só um quadrado de 10 km no centro do município), `--max-cenas`, `--nuvem-max`, `--queda-ndvi`, `--ndvi-final`, `--area-min-ha`.

Testes e verificação de estilo:

```bash
python -m pytest -q
python -m ruff check .
```

Ver `docs/metodologia.md` para o metodo, `docs/decisoes.md` para as decisoes e `docs/dados.md` para as fontes.

## Rodar com Docker

A imagem (`ghcr.io/beraymundo/inovacar-radar`, publicada a cada tag `v*`) dispensa instalar Python. O comando `ponte` está na imagem a partir da versão 1.1.0 (a 1.0.0 traz só o radar); os scripts que baixam dados e imagens (`scripts/preparar_ponte.py` e `scripts/imagens_ponte.py`) rodam fora dela. A raiz do projeto dentro do contêiner é `/trabalho`: o código deduz a raiz como a pasta-mãe da pasta do YAML, então `config/`, `dados/` e `saidas/` precisam ser irmãs. Os caminhos do YAML são relativos a essa raiz.

```bash
docker pull ghcr.io/beraymundo/inovacar-radar:latest
docker run --rm ghcr.io/beraymundo/inovacar-radar:latest --version

# Em uma pasta com config/, dados/ e saidas/ (Linux/macOS; no PowerShell, use ${PWD} e escreva tudo numa linha, sem as barras):
docker run --rm \
  -v "$PWD/config:/trabalho/config:ro" \
  -v "$PWD/dados:/trabalho/dados" \
  -v "$PWD/saidas:/trabalho/saidas" \
  ghcr.io/beraymundo/inovacar-radar:latest \
  executar --config /trabalho/config/lagoa_do_mato.yaml --epoca validacao --calibrar
```

Para a ponte, com o mapa e os alertas já baixados em `dados/`, os volumes são os mesmos e muda só o fim do comando: `ponte propor --config /trabalho/config/lagoa_do_mato.yaml`. A cada envio ao repositório, o fluxo `propor`, `revisar`, `aplicar` e `desfazer` roda no contêiner com um município inventado, e os testes rodam no Linux e no Windows; no macOS, rodam a cada versão.

O contêiner roda como usuário comum (uid 1000); em Linux, a pasta `saidas/` precisa permitir escrita a esse usuário. Para construir localmente: `docker build -t inovacar .`.

## Fontes de dados e licenças

O **código** deste repositório é Apache 2.0. Os **dados não são redistribuídos aqui**: cada pessoa os baixa das fontes originais com o código de `src/inovacar/fontes.py` e `scripts/preparar_ponte.py` (a pasta `dados/` não vai para o Git). Detalhes, datas de acesso e conferências em `docs/dados.md`.

| Fonte | Uso | Licença / termos | Atribuição |
|---|---|---|---|
| Copernicus Sentinel-2 L2A, via Earth Search (AWS / Element 84) | mosaicos | Aviso legal do Copernicus Sentinel (o STAC rotula como "proprietary"; o registro da AWS diz acesso "free, full and open"). O PDF do aviso não foi lido | "Contains modified Copernicus Sentinel data [ano]"; acesso via Earth Search (earth-search.aws.element84.com) |
| MapBiomas Brasil, Coleção 10 (2024), via espelho público no Source Cooperative / WRI | base de vegetação nativa | O espelho declara CC BY-SA 4.0; o catálogo do Earth Engine lista o asset oficial como CC BY-4.0. Adotamos a mais restritiva. O espelho é de terceiros, não o canal oficial | "MapBiomas Project - Collection 10 of the Annual Land Use Land Cover Maps of Brazil" (mapbiomas.org) |
| PRODES e DETER (INPE / TerraBrasilis) | alertas da ponte; concordância do radar (PRODES) | CC BY-SA 4.0 (terrabrasilis.dpi.inpe.br/?p=1216) | Assis, L. F. F. G. et al. (2019). TerraBrasilis: A Spatial Data Analytics Infrastructure for Large-Scale Thematic Mapping. ISPRS Int. J. Geo-Inf. 8(11):513. doi:10.3390/ijgi8110513 |
| FBDS, Mapeamento em Alta Resolução dos Biomas Brasileiros (imagens de 2013, 2019, 2020 ou 2021, conforme o município) | mapa de referência da ponte (MA, TO, GO, PI, MS e RS) | Sem licença nomeada; os metadados dizem "Restrições Legais: Irrestrito" | "FBDS, Mapeamento em Alta Resolução dos Biomas Brasileiros" (geo.fbds.org.br) |
| IJSN, uso do solo do ES 2019-2020, via Geobases | mapa de referência do exemplo da ponte (ES) | "Public Domain (PD)" no metadado | "IJSN e Geobases" |
| ESA WorldCover 10 m 2021 v200 | base alternativa, para comparação | CC BY 4.0 | (c) ESA WorldCover project / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium. Zanaga, D. et al. ESA WorldCover 10 m 2021 v200. doi:10.5281/zenodo.7254221 |
| IBGE, Malha Municipal (API de malhas v3) | limite do município | Licença aberta explícita **não encontrada**; vale o "Leia-me" da malha (limite estatístico, não demarcação legal) | "IBGE, Malha Municipal". O limite é de referência estatística |
| Sicar, WFS público (SFB/MGI) | imóveis do CAR | Licença ou termos de uso **não encontrados**; o serviço é aberto, sem autenticação | "SFB/MGI, Sicar, consulta pública". Resultado por imóvel é indicativo, não ato oficial |
| Sinaflor (Ibama), autorizações de supressão de vegetação, via WFS Pamgia | só o cruzamento opcional (subcomando `autorizacoes`) | Licença ou termos de uso **não encontrados**; o dado é baixado na hora por quem roda e **não é redistribuído** aqui | "Ibama, Sinaflor, autorizações de supressão de vegetação (Pamgia)". A classe resultante é indicativa: "sem autorização encontrada nas bases consultadas" não prova irregularidade |

Observações:

- Produtos derivados que redistribuam dados do PRODES, do DETER ou do MapBiomas (por exemplo mapas e GeoPackages publicados) devem sair em **CC BY-SA 4.0**, com a atribuição acima.
- Antes de publicar listas por imóvel (`cod_imovel`), confirmar com o SFB/MGI ou a Enap se a redistribuição é permitida; os termos do Sicar e do IBGE não foram encontrados.

## Licença

Código: Apache 2.0. Ver `LICENSE`. Os dados de terceiros seguem as licenças da tabela acima.
