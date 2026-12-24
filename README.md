# InovaCAR: radar de mapa desatualizado

Protótipo para o **Desafio 2 do InovaCAR** (Enap, MGI, FBDS): apontar onde o mapa de referência de vegetação usado na análise do Cadastro Ambiental Rural (CAR) ficou desatualizado.

O mapa de referência envelhece: vegetação é derrubada ou regenera, e a checagem automática do Sicar passa a errar. Esta ferramenta compara a base de vegetação nativa com imagens de satélite recentes e gratuitas, marca indícios de perda de vegetação nativa, cruza com os imóveis do CAR e entrega à equipe estadual uma **lista priorizada de imóveis para análise** e a **base de vegetação atualizada** (a base menos os indícios), com a concordância com o PRODES/INPE medida e declarada.

Mudança vista por satélite não prova irregularidade: pode haver supressão autorizada. A lista serve para priorizar a análise, não para acusar.

## Como funciona

1. **Mosaico sem nuvem**: junta as imagens Sentinel-2 de uma estação seca, descarta pixels com nuvem e fica com a mediana.
2. **Detecção de indícios de perda**: compara mosaicos da mesma estação em anos diferentes, dentro da vegetação nativa da base de referência (MapBiomas 2024, sem o que o PRODES de anos anteriores já marcou). Duas camadas unidas: queda de NDVI (qualquer mancha de 1 ha ou mais) e queda de NBR (só manchas de 12 ha ou mais).
3. **União das épocas**: o produto une as detecções 2024 x 2025 e 2024 x 2026, e cada mancha guarda a época em que apareceu.
4. **Cruzamento com o CAR**: soma os hectares de indício por imóvel, sem contar duas vezes onde os imóveis se sobrepõem.
5. **Saídas**: tabela priorizada (CSV), camadas (GeoPackage), base de vegetação atualizada (GeoTIFF COG) e mapa interativo (HTML).
   Cada etapa da CLI também acrescenta (tempo, pico de memória, km², cenas, versão, argumentos) a `execucao.json` na pasta da época.
6. **Concordância com o PRODES/INPE**: limiares ajustados numa metade da área (xadrez de blocos de 5 km) e concordância medida na outra.

Tudo com dados abertos e bibliotecas de código aberto, sem serviço pago. Para usar em outro município, basta trocar o arquivo em `config/`. Método completo em `docs/metodologia.md`.

## Resultados (rodadas de 20/12/2026)

- **Lagoa do Mato (MA), Cerrado, produto** (base MapBiomas 2024 contra 2025 e 2026): 7.454 ha com indício de perda de vegetação nativa em 419 manchas, 5.586 ha dentro de imóveis do CAR; 382 imóveis na fila de análise, 129 de prioridade alta; 3,4% da vegetação nativa da base com indício.
- **Concordância com o PRODES/INPE, validação** (detecção 2024 x 2025, metade do município não usada no ajuste): precisão 0,75, revocação 0,74, F1 0,75. Sem os dois maiores polígonos do PRODES: F1 0,72. Por tamanho da mancha do PRODES, na mesma metade: revocação 0,35 abaixo de 5 ha e 0,81 acima de 50 ha (na área toda: 0,31 e 0,83).
- **Concordância do produto** com o PRODES 2025 mais o PRODES 2026 **preliminar** (município todo, incluindo a metade usada no ajuste dos limiares contra o PRODES 2025; o PRODES 2026 não entrou na calibração): precisão 0,78, revocação 0,70, F1 0,74.
- **Santa Maria de Jetibá (ES), Mata Atlântica**, mesmos limiares, sem recalibrar: 25 ha com indício em 14 manchas; concordância baixa com o PRODES/INPE (F1 0,22), medida numa referência pequena (41,6 ha, quase toda em manchas menores que 5 ha). Outro bioma pede limiares próprios.
- **Itanhangá (MT), Amazônia: não funcionou.** F1 0,00 contra o PRODES/INPE com os mesmos limiares e 0,07 na metade de teste depois de recalibrar: a vegetação caiu entre agosto e outubro e já estava verde no inverno seguinte. Não use nesse bioma sem validação local (`docs/resultados.md`).

O PRODES não é verdade de campo, e nenhuma mancha foi conferida em campo. Indício de perda não prova irregularidade.

## Instalação

Requer **Python 3.13 ou mais novo** e internet (os dados e as imagens vêm de fontes abertas). Tempos medidos em clone limpo (20/12/2026): instalar, 3 a 4 minutos; baixar os dados de Lagoa do Mato, cerca de 2 minutos; rodar uma janela de 5 km, cerca de 3 minutos; rodar o município inteiro, algumas horas.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # Windows
# .venv/bin/python -m pip install -e ".[dev]"     # Linux e macOS
```

## Baixar os dados (antes de qualquer `executar`)

Os dados não vêm no repositório. Baixe-os uma vez por área (cerca de 2 minutos para Lagoa do Mato); sem isso a CLI para com a mensagem "faltam os dados de <area>":

```bash
python -m inovacar.fontes --codigo-ibge 2105922 --uf MA --bioma cerrado --saida dados/lagoa_do_mato
```

## Fluxo rápido (janela de 5 km, ~10 min)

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

## Uso

Cada area tem um arquivo em `config/<area>.yaml` (nome, UF, codigo IBGE, EPSG metrico, caminhos dos dados, periodos das epocas, classes de vegetacao nativa e ano do PRODES). Os dados ficam em `dados/<area>/` e as saidas em `saidas/<area>/<epoca>/`.

```bash
inovacar executar --config config/lagoa_do_mato.yaml --epoca validacao --calibrar   # tudo em sequencia, calibrando
inovacar executar --config config/santa_maria_de_jetiba.yaml --epoca validacao \
    --limiares saidas/lagoa_do_mato/validacao/limiares.json   # outra area, sem recalibrar
```

Produto atual (uniao das epocas `validacao`, 2024 x 2025, e `atual`, 2024 x 2026), em `saidas/<area>/produto/`:

```bash
inovacar executar --config config/lagoa_do_mato.yaml --epoca atual \
    --limiares saidas/lagoa_do_mato/validacao/limiares.json   # 2024 x 2026, sem recalibrar
inovacar unir     --config config/lagoa_do_mato.yaml        # une validacao e atual (padrao de --epocas)
inovacar cruzar   --config config/lagoa_do_mato.yaml --epoca produto
inovacar base     --config config/lagoa_do_mato.yaml --epoca produto
inovacar mapa     --config config/lagoa_do_mato.yaml --epoca produto --anonimizar
inovacar relatorio --config config/lagoa_do_mato.yaml --epoca produto --anonimizar
```

Etapas separadas (todas aceitam `--config` e `--epoca validacao|atual|produto`):

| Comando | O que faz | Saidas |
|---|---|---|
| `mosaico` | busca Sentinel-2 no Earth Search, mascara pelo SCL e grava a mediana das duas epocas | `mosaico_base.tif`, `mosaico_final.tif` (COG) e `.json` com o relatorio |
| `acuracia` | calibra os limiares em metade da area (xadrez de blocos) e mede precisao, revocacao e F1 contra o PRODES na outra metade | `acuracia.json`, `limiares.json` |
| `rgb` | mosaicos em cor natural (antes e depois), com o mesmo estiramento, para o mapa | `rgb_base.tif`, `rgb_final.tif` |
| `detectar` | indicios de perda de vegetacao nativa: camada NDVI (area minima de 1 ha) unida a camada NBR (manchas de 12 ha ou mais, se calibrada); usa `limiares.json` se existir | `perda.gpkg`, `perda.tif`, `limiares_usados.json` |
| `unir` | une as deteccoes de varias epocas (padrao: `validacao` e `atual`; outras com `--epocas`) num produto, com a epoca de deteccao de cada mancha; pasta de saida `produto` (ou `--saida-epoca`) | `perda.gpkg`, `perda.tif`, `uniao.json`, `limiares_usados.json` |
| `cruzar` | hectares de indicio por imovel do CAR, sem contar duas vezes no total | `imoveis_prioridade.csv`, `.gpkg`, `resumo.json` |
| `base` | base de vegetacao atualizada (base menos os indicios) e indice de defasagem | `base_atualizada.tif` (COG), `base_atualizada.json` |
| `mapa` | mapa interativo e figura; com `--anonimizar`, sem codigo nem contorno de imovel (so os poligonos de indicio) | `mapa.html` e `mapa.png`; com `--anonimizar`, `mapa_anonimo.html` e `mapa_anonimo.png` |
| `relatorio` | relatorio HTML da rodada; com `--anonimizar`, sem codigo de imovel, com a area do imovel em faixas (<100, 100-500, 500-1000, >1000 ha) e sem o percentual de perda | `relatorio.html`; com `--anonimizar`, `relatorio_anonimo.html` e `imoveis_prioridade_anonimizado.csv` |
| `amostrar` | sorteia pontos estratificados (indicio de perda, vegetacao estavel, outros; tamanhos com `--n-perda`, `--n-estavel`, `--n-outros`, `--semente`) e gera imagens antes/depois para rotular a mao | `amostra/pontos.csv`, `amostra/pontos_estratos.json`, `amostra/png/` |
| `acuracia-pontos` | le o CSV rotulado (`--rotulos`, coluna `rotulo`: perda, sem_perda ou incerto) e calcula a exatidao ajustada por area (estimador de Olofsson et al., 2014) | `acuracia_pontos.json` |
| `autorizacoes` | cruza cada poligono de indicio com as autorizacoes de supressao do Sinaflor/Ibama (baixa em `dados/<area>/autorizacoes.gpkg` se faltar; `--baixar-autorizacoes` forca). Classes: com autorizacao registrada (>= 80% coberto por autorizacao vigente), parcial / a conferir (10% a 80% ou sem data), sem autorizacao encontrada nas bases consultadas (< 10%). Depois, `mapa`, `relatorio` e `executar` com `--com-autorizacoes` mostram a classe (sem essa flag nada muda) | `perda_autorizacao.gpkg`, `autorizacoes_resumo.json`, colunas `ha_*` na fila |
| `executar` | `mosaico`, (`rgb` com `--com-rgb`), (`acuracia` com `--calibrar`), `detectar`, `cruzar`, `mapa`, `base` e `relatorio` em sequencia | as de cada etapa |

Os limiares so sao calibrados com `acuracia` (ou `executar --calibrar`), em duas etapas: limiares de NDVI e, com eles fixos, a camada NBR de manchas grandes, que so entra se melhorar o F1 da calibracao. `--limiares arquivo.json` aplica limiares de outra area ou epoca sem recalibrar (com `acuracia`, grava `acuracia_sem_recalibrar.json`), e `limiares_usados.json` registra o que foi usado. A concordancia e medida so dentro do municipio e onde ha dado, e o PRODES de anos anteriores ao de referencia sai da mascara de vegetacao. Uma amostra de 100 pontos (`amostrar`, `acuracia-pontos`) foi rotulada as cegas por um agente de IA olhando o Sentinel-2 de 10 m: rotulador unico, nao e verdade de campo nem referencia independente. Resultados e ressalvas em `docs/resultados.md`.

**Sobre a anonimização.** `--anonimizar` troca o código do imóvel por "Imovel NN", tira o contorno dos imóveis do mapa, troca a área do imóvel por faixa e omite o percentual de perda (com os hectares de perda ele permitiria recalcular a área). Isso **reduz, mas não elimina, o risco de reidentificação**: os polígonos de indício de perda são públicos (têm o mesmo caráter dos do PRODES) e podem ser cruzados com o Sicar para achar o imóvel. Trate os arquivos anonimizados como de circulação restrita se o risco importar. As tabelas não anonimizadas (`imoveis_prioridade.csv`) trazem o código do imóvel, dado público do Sicar, e nunca nome ou CPF.

Opcoes uteis: `--janela-km 10` (testa so um quadrado de 10 km no centro do municipio), `--max-cenas`, `--nuvem-max`, `--queda-ndvi`, `--ndvi-final`, `--area-min-ha`.

Testes e verificacao de estilo:

```bash
python -m pytest -q
python -m ruff check .
```

Ver `docs/metodologia.md` para o metodo, `docs/decisoes.md` para as decisoes e `docs/dados.md` para as fontes.

## Ponte: levar os alertas ao mapa de referência (em desenvolvimento)

`inovacar ponte` junta PRODES, DETER e os indícios do radar numa lista de mudanças propostas, mostra cada uma com imagem antes e depois para uma pessoa aceitar ou recusar, e gera uma nova versão do mapa de vegetação, com histórico e opção de desfazer. O passo a passo, o formato e os limites estão em [docs/ponte.md](docs/ponte.md).

## Rodar com Docker

A imagem (`ghcr.io/beraymundo/inovacar-radar`, publicada a cada tag `v*`) dispensa instalar Python. A raiz do projeto dentro do contêiner é `/trabalho`: o código deduz a raiz como a pasta-mãe da pasta do YAML, então `config/`, `dados/` e `saidas/` precisam ser irmãs. Os caminhos do YAML são relativos a essa raiz.

```bash
docker pull ghcr.io/beraymundo/inovacar-radar:latest
docker run --rm ghcr.io/beraymundo/inovacar-radar:latest --version

# Em uma pasta com config/, dados/ e saidas/ (Linux/macOS; no PowerShell use ${PWD}):
docker run --rm \
  -v "$PWD/config:/trabalho/config:ro" \
  -v "$PWD/dados:/trabalho/dados" \
  -v "$PWD/saidas:/trabalho/saidas" \
  ghcr.io/beraymundo/inovacar-radar:latest \
  executar --config /trabalho/config/lagoa_do_mato.yaml --epoca validacao --calibrar
```

O contêiner roda como usuário comum (uid 1000); em Linux, a pasta `saidas/` precisa permitir escrita a esse usuário. Para construir localmente: `docker build -t inovacar .`.

## Fontes de dados e licenças

O **código** deste repositório é Apache 2.0. Os **dados não são redistribuídos aqui**: cada pessoa os baixa das fontes originais com o código de `src/inovacar/fontes.py` (a pasta `dados/` não vai para o Git). Detalhes, datas de acesso e conferências em `docs/dados.md`.

| Fonte | Uso | Licença / termos | Atribuição |
|---|---|---|---|
| Copernicus Sentinel-2 L2A, via Earth Search (AWS / Element 84) | mosaicos | Aviso legal do Copernicus Sentinel (o STAC rotula como "proprietary"; o registro da AWS diz acesso "free, full and open"). O PDF do aviso não foi lido | "Contains modified Copernicus Sentinel data [ano]"; acesso via Earth Search (earth-search.aws.element84.com) |
| MapBiomas Brasil, Coleção 10 (2024), via espelho público no Source Cooperative / WRI | base de vegetação nativa | O espelho declara CC BY-SA 4.0; o catálogo do Earth Engine lista o asset oficial como CC BY-4.0. Adotamos a mais restritiva. O espelho é de terceiros, não o canal oficial | "MapBiomas Project - Collection 10 of the Annual Land Use Land Cover Maps of Brazil" (mapbiomas.org) |
| PRODES e DETER (INPE / TerraBrasilis) | acurácia (PRODES) e conferência (DETER) | CC BY-SA 4.0 (terrabrasilis.dpi.inpe.br/?p=1216) | Assis, L. F. F. G. et al. (2019). TerraBrasilis: A Spatial Data Analytics Infrastructure for Large-Scale Thematic Mapping. ISPRS Int. J. Geo-Inf. 8(11):513. doi:10.3390/ijgi8110513 |
| ESA WorldCover 10 m 2021 v200 | base alternativa, para comparação | CC BY 4.0 | (c) ESA WorldCover project / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium. Zanaga, D. et al. ESA WorldCover 10 m 2021 v200. doi:10.5281/zenodo.7254221 |
| IBGE, Malha Municipal (API de malhas v3) | limite do município | Licença aberta explícita **não encontrada**; vale o "Leia-me" da malha (limite estatístico, não demarcação legal) | "IBGE, Malha Municipal". O limite é de referência estatística |
| Sicar, WFS público (SFB/MGI) | imóveis do CAR | Licença ou termos de uso **não encontrados**; o serviço é aberto, sem autenticação | "SFB/MGI, Sicar, consulta pública". Resultado por imóvel é indicativo, não ato oficial |
| Sinaflor (Ibama), autorizações de supressão de vegetação, via WFS Pamgia | só o cruzamento opcional (subcomando `autorizacoes`) | Licença ou termos de uso **não encontrados**; o dado é baixado na hora por quem roda e **não é redistribuído** aqui | "Ibama, Sinaflor, autorizações de supressão de vegetação (Pamgia)". A classe resultante é indicativa: "sem autorização encontrada nas bases consultadas" não prova irregularidade |

Observações:

- Produtos derivados que redistribuam dados do PRODES, do DETER ou do MapBiomas (por exemplo mapas e GeoPackages publicados) devem sair em **CC BY-SA 4.0**, com a atribuição acima.
- Antes de publicar listas por imóvel (`cod_imovel`), confirmar com o SFB/MGI ou a Enap se a redistribuição é permitida; os termos do Sicar e do IBGE não foram encontrados.

## Licença

Código: Apache 2.0. Ver `LICENSE`. Os dados de terceiros seguem as licenças da tabela acima.
