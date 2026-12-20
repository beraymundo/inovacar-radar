# Decisões técnicas vigentes

Tomadas pelo orquestrador em 2026-12-19, por delegação do coordenador. Mudança de decisão: registrar aqui com data e motivo.

## Produto

**Radar de mapa desatualizado** (ideia A do plano), com mosaico sem nuvem (B1) como etapa interna. Ferramenta de linha de comando em Python que, para um município:

1. monta mosaicos Sentinel-2 sem nuvem de duas épocas secas (mediana, máscara SCL);
2. detecta perda de vegetação nativa em relação à base de referência;
3. cruza as áreas de perda com os imóveis do CAR;
4. gera lista priorizada de imóveis (hectares de perda), GeoPackage, GeoTIFF (COG) e mapa HTML;
5. mede e declara a acurácia contra uma referência independente.

## Áreas

| Papel | Município | Código IBGE | Projeção métrica |
|---|---|---|---|
| Principal (Cerrado, muita mudança) | Lagoa do Mato (MA) | 2105922 | SIRGAS 2000 / UTM 23S, EPSG:31983 |
| Generalização (Mata Atlântica) | Santa Maria de Jetibá (ES) | conferir no IBGE | SIRGAS 2000 / UTM 24S, EPSG:31984 |

Motivo: ver `docs\plano.md`, seção 11 (mudança espalhada em muitos polígonos, muitos imóveis, uma cena só; par do ES com muita vegetação para medir alarme falso).

## Épocas

- **Validação:** junho a agosto de 2024 contra junho a agosto de 2025. Corresponde aproximadamente ao PRODES 2025 (ago/2024 a jul/2025), usado como referência de acurácia.
- **Produto atual:** junho a agosto de 2025 contra junho a agosto de 2026, para mostrar o radar com dados recentes.
- Sempre a mesma estação do ano nas duas épocas, para a seca não parecer desmatamento.

## Dados

- Sentinel-2 L2A: Earth Search (STAC, `https://earth-search.aws.element84.com/v1`, coleção `sentinel-2-l2a`), leitura de recortes COG, 10 m.
- Base de vegetação nativa: MapBiomas, coleção mais recente disponível, último ano publicado; classes naturais (floresta, savana, campo e outras formações naturais não florestais).
- Imóveis: WFS público do Sicar (`geoserver.car.gov.br`), só geometria, código do imóvel, área, situação. Sem nome nem CPF.
- Referências: PRODES (WFS do INPE) para acurácia; DETER e MapBiomas Alerta só como conferência.
- Limite municipal: API de malhas do IBGE.

## Método (versão 1)

- Índices: NDVI e NBR por mosaico.
- Perda = pixel de vegetação nativa na base **e** queda de NDVI acima de um limiar **e** NDVI final abaixo de um limiar. Limiares calibrados em uma metade da área e medidos na outra metade (não medir acerto com os mesmos dados da calibração).
- Área mínima: 1 ha (efeito de borda entre 30 m do MapBiomas e 10 m do Sentinel-2).
- Processamento em blocos, para caber em cerca de 2 a 4 GB de RAM livre.
- Acurácia: precisão e revocação por área contra o PRODES 2025 na metade de teste, mais amostra de pontos conferidos por imagem. Declarar os números como vierem.

## Engenharia

- Python 3.13 ou mais novo. Ambiente local em `.venv\`. Sem QGIS: figuras com matplotlib, mapa com folium.
- Código em `src\inovacar\`, testes offline em `tests\`, configuração por área em `config\*.yaml` (generalizar = trocar o arquivo de configuração).
- Licença: **Apache 2.0** (código aberto, permissiva, com proteção de patentes; atende ao "sem lock-in" do Briefing).
- Repositório GitHub **privado** até o usuário decidir publicar (publicar é ato dele). Commits feitos só pelo orquestrador, no padrão Conventional Commits em português (`feat:`, `fix:`, `test:`, `docs:`, `ci:`, `chore:`).
- CI: GitHub Actions com ruff e pytest a cada push e pull request. CD: ao criar tag `v*`, gerar pacote e Release no GitHub; mapa de demonstração no GitHub Pages quando o repositório for público.
