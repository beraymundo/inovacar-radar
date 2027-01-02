# Decisões técnicas vigentes

> Este documento cita arquivos de trabalho que não são publicados (como `numeros.md`, `plano.md`, `formulario.md`, `respostas_formulario.md`, `backlog.md`, `log.md` e a pasta `saidas`).

Tomadas em 2026-12-19. Mudança de decisão: registrar aqui com data e motivo.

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
- **Produto atual:** junho a agosto de **2024** (ano da base MapBiomas) contra junho a agosto de 2026 (mudado em 19/12: com 2025 x 2026, a perda de 2024-2025 ficaria fora e a base seguiria errada ali sem alerta).
- Sempre a mesma estação do ano nas duas épocas, para a seca não parecer desmatamento.

## Dados

- Sentinel-2 L2A: Earth Search (STAC, `https://earth-search.aws.element84.com/v1`, coleção `sentinel-2-l2a`), leitura de recortes COG, 10 m.
- Base de vegetação nativa: MapBiomas, coleção mais recente disponível, último ano publicado; classes naturais (floresta, savana, campo e outras formações naturais não florestais).
  - **2026-12-19:** o MapBiomas não abriu sem login (403 no armazenamento público). Base provisória: **ESA WorldCover 2021, 10 m** (CC BY 4.0), classes 10, 20, 90 e 95; campo (30) fica fora por misturar pasto, o que torna o radar conservador em campo nativo. Volta ao MapBiomas se houver acesso aberto, ou se o Bernardo baixar o arquivo com a conta dele.
  - **2026-12-19, depois:** achado acesso aberto ao MapBiomas Coleção 10 (2019 a 2024, 30 m) num espelho público de terceiros (WRI, Source Cooperative), licença declarada CC BY-SA 4.0. **Base principal: MapBiomas 2024**, classes 3, 4, 5, 6, 11, 12, 49, 50 (campo nativo incluído; pastagem fora). WorldCover fica como teste de sensibilidade (`config\*_worldcover.yaml`). Dizer nos textos que é espelho não oficial e que a Coleção 11 oficial exige login. Área mínima de 1 ha volta a se justificar pela borda 30 m x 10 m.
  - Vegetação da base: tirar dela o que o PRODES já marcou como desmatado de 2020 a 2024 (a base de 2024 pode não ter captado tudo).
  - Acurácia: só dentro do limite do município e onde há dado; reportar também sem os dois maiores polígonos do PRODES 2025 (42% da área) e por classe de tamanho. Limiares calibrados em Lagoa do Mato (validação) são aplicados sem recalibrar à época atual e ao ES. Linguagem: "concordância com o PRODES/INPE", não "acerto" nem "desmatamento real"; "indício de perda", não "perda".
- Imóveis: WFS público do Sicar (`geoserver.car.gov.br`), só geometria, código do imóvel, área, situação. Sem nome nem CPF.
- Referências: PRODES (WFS do INPE) para acurácia; DETER e MapBiomas Alerta só como conferência.
- Limite municipal: API de malhas do IBGE.

## Método (versão 1)

- Índices: NDVI e NBR por mosaico.
- Perda = pixel de vegetação nativa na base **e** queda de NDVI acima de um limiar **e** NDVI final abaixo de um limiar. Limiares calibrados em uma metade da área e medidos na outra metade (não medir a concordância com os mesmos dados da calibração).
- Área mínima: 1 ha (efeito de borda entre 30 m do MapBiomas e 10 m do Sentinel-2).
- Processamento em blocos, para caber em cerca de 2 a 4 GB de RAM livre.
- Acurácia: precisão e revocação por área contra o PRODES 2025 na metade de teste (e, para o produto, contra o PRODES 2025 mais o 2026 preliminar, no município todo). A amostra de pontos conferidos por imagem tem código pronto (`amostrar`, `acuracia-pontos`), e foi rotulada por um agente de IA (`docs/resultados.md`), não por pessoa: por isso não é prometida como acurácia. Declarar os números como vierem.

## Engenharia

- Python 3.13 ou mais novo. Ambiente local em `.venv\`. Sem QGIS: figuras com matplotlib, mapa com folium.
- Código em `src\inovacar\`, testes offline em `tests\`, configuração por área em `config\*.yaml` (generalizar = trocar o arquivo de configuração).
- Licença: **Apache 2.0** (código aberto, permissiva, com proteção de patentes; atende ao "sem lock-in" do Briefing).
- Repositório GitHub **público** desde 20/12/2026. Commits no padrão Conventional Commits em português (`feat:`, `fix:`, `test:`, `docs:`, `ci:`, `chore:`).
- CI: GitHub Actions com ruff e pytest a cada push e pull request. CD: ao criar tag `v*`, gerar pacote e Release no GitHub; mapa de demonstração no GitHub Pages quando o repositório for público.
