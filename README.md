# InovaCAR: radar de mapa desatualizado

Protótipo para o **Desafio 2 do InovaCAR** (Enap, MGI, FBDS): manter atual o mapa de referência de vegetação usado na análise do Cadastro Ambiental Rural (CAR).

O mapa de referência envelhece: vegetação é derrubada ou regenera, e a checagem automática do Sicar passa a errar. Esta ferramenta compara a base de vegetação nativa com imagens de satélite recentes e gratuitas, marca onde houve perda, cruza com os imóveis do CAR e entrega à equipe estadual uma **lista priorizada de imóveis para análise**, com a acurácia medida e declarada.

Mudança vista por satélite não prova irregularidade: pode haver supressão autorizada. A lista serve para priorizar a análise, não para acusar.

## Como funciona

1. **Mosaico sem nuvem**: junta as imagens Sentinel-2 de uma estação seca, descarta pixels com nuvem e fica com a mediana.
2. **Detecção de perda**: compara dois mosaicos da mesma estação em anos diferentes, dentro da vegetação nativa da base de referência (MapBiomas).
3. **Cruzamento com o CAR**: soma os hectares de perda por imóvel.
4. **Saídas**: tabela priorizada (CSV), camadas (GeoPackage e GeoTIFF COG) e mapa interativo (HTML).
5. **Acurácia**: comparação com o PRODES (INPE) em metade da área não usada para calibrar.

Tudo com dados abertos e bibliotecas de código aberto, sem serviço pago. Para usar em outro município, basta trocar o arquivo em `config/`.

## Instalação

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # Windows
# .venv/bin/python -m pip install -e ".[dev]"     # Linux e macOS
```

## Uso

Cada area tem um arquivo em `config/<area>.yaml` (nome, UF, codigo IBGE, EPSG metrico, caminhos dos dados, periodos das epocas, classes de vegetacao nativa e ano do PRODES). Os dados ficam em `dados/<area>/` e as saidas em `saidas/<area>/<epoca>/`.

```bash
inovacar executar --config config/lagoa_do_mato.yaml --epoca validacao --calibrar   # tudo em sequencia, calibrando
inovacar executar --config config/santa_maria_de_jetiba.yaml --epoca validacao \
    --limiares saidas/lagoa_do_mato/validacao/limiares.json   # outra area, sem recalibrar
```

Etapas separadas (todas aceitam `--config` e `--epoca validacao|atual`):

| Comando | O que faz | Saidas |
|---|---|---|
| `mosaico` | busca Sentinel-2 no Earth Search, mascara pelo SCL e grava a mediana das duas epocas | `mosaico_base.tif`, `mosaico_final.tif` (COG) e `.json` com o relatorio |
| `acuracia` | calibra os limiares em metade da area (xadrez de blocos) e mede precisao, revocacao e F1 contra o PRODES na outra metade | `acuracia.json`, `limiares.json` |
| `detectar` | perda de vegetacao nativa (queda de NDVI) com area minima de 1 ha; usa `limiares.json` se existir | `perda.gpkg`, `perda.tif` |
| `cruzar` | hectares de perda por imovel do CAR, sem contar duas vezes no total | `imoveis_prioridade.csv`, `.gpkg`, `resumo.json` |
| `mapa` | mapa interativo e figura | `mapa.html`, `mapa.png` |

Os limiares so sao calibrados com `acuracia` (ou `executar --calibrar`); `--limiares arquivo.json` aplica limiares de outra area ou epoca sem recalibrar, e `limiares_usados.json` registra o que foi usado. A acuracia e medida so dentro do municipio e onde ha dado, e o PRODES de anos anteriores ao de referencia sai da mascara de vegetacao.

Opcoes uteis: `--janela-km 10` (testa so um quadrado de 10 km no centro do municipio), `--max-cenas`, `--nuvem-max`, `--queda-ndvi`, `--ndvi-final`, `--area-min-ha`.

Testes e verificacao de estilo:

```bash
python -m pytest -q
python -m ruff check .
```

Ver `docs/decisoes.md` para o metodo e `docs/dados.md` para as fontes.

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

## Licença

Apache 2.0. Ver `LICENSE`.
