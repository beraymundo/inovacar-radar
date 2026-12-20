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

Em construção. Ver `docs/decisoes.md` para o método e `docs/dados.md` para as fontes.

## Licença

Apache 2.0. Ver `LICENSE`.
