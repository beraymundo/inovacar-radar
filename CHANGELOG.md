# Registro de mudanças

Todas as mudanças relevantes deste projeto ficam registradas aqui.

O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto usa [Versionamento Semântico](https://semver.org/lang/pt-BR/). Os números das versões 1.0.0 e 1.1.0 vêm de `docs/resultados.md`, e os da 0.1.0, da rodada na janela de 10 km registrada na Release v0.1.0; "concordância" é sempre com o PRODES/INPE, que não é verdade de campo, e o que o radar marca é "indício de perda", não desmatamento confirmado.

## [Não lançado]

- **A ponte passou pelos seis biomas.** Rodou em 10 municípios do Pampa, sorteados, e nos 7 que faltavam em Goiás e Mato Grosso do Sul: são 912 municípios em seis estados, sempre como ensaio (`docs/estado_inteiro.md`).
- `scripts/amostra_pontos_ponte.py`: conferência cega de pontos do mapa em imagem, por uma pessoa, num município ou num estado (`docs/amostra_pontos.md`, método escrito antes dos resultados).
- Município de divisa: `segundo_bioma` no arquivo de configuração faz o `preparar_ponte.py` juntar o PRODES dos dois biomas. Os ensaios por estado continuam contando só o bioma maior.
- `ponte servir` no celular: uma mancha por vez, a imagem alterna entre antes e depois com um toque, os botões ficam presos embaixo e a próxima pendente aparece sozinha. No computador nada muda.
- `ponte servir --links-simples`: endereços `/analista` e `/painel`, sem código, para testes numa rede de confiança. O padrão continua com código no link.
- Importar decisões avisa quantas perdas antigas vieram aceitas em lote num CSV feito à mão.
- `scripts/conferir_estado.py resumo` mede também só a área retirada: nos municípios de Cerrado do Maranhão, o MapBiomas 2024 não vê vegetação em 68,3% dela, contra 8,4% no resto do mapa (`docs/exatidao_estado.md`).
- `scripts/tamanho_fila.py`: mede a fila de revisão de um estado. No Maranhão, 2% das manchas somam metade da área, e 78% são de perda antiga (`docs/estado_inteiro.md`).
- Documentos: "tempo de revisão não medido" passa a dizer "de uma analista", porque o autor já revisou 60 manchas; estados e anos dos mapas atualizados no README, `docs/escala.md` e `docs/decisoes.md`.

## [1.6.0] - 2026-12-31

- **`inovacar ponte servir`: a revisão como site interno, para várias pessoas** (`docs/ponte.md`). Lotes reservados por analista, cada decisão gravada na hora, painel de andamento com taxa de recusa por fonte, idade e tamanho, e ordem opcional por aprendizado (muda só a ordem). Padrão em `127.0.0.1`. Não tem login nem permissões, não foi testado em uso real e não tem ligação com o Sicar. O mapa continua saindo só de `ponte aplicar`.
- **Página de revisão: a pergunta do cartão agora é sobre a imagem mais recente** ("a vegetação natural sumiu dentro do contorno?"). Num teste com uma pessoa, perdas antigas com a área já aberta nas duas imagens foram recusadas como "sem mudança visível". Nesses casos o cartão avisa e pede uma confirmação antes de recusar. Os motivos e o CSV não mudaram.
- Página de revisão no celular: sem as dicas de tecla, botões maiores e imagens uma abaixo da outra.
- **A ponte roda nos seis biomas do PRODES** (antes, só Cerrado e Amazônia). Rodou em 223 municípios do Piauí, 116 deles na Caatinga, e em 74 de Mato Grosso do Sul, com Mata Atlântica e Pantanal, como ensaio (`docs/estado_inteiro.md`). Os 107 municípios do Piauí já rodados deram os mesmos números. Em cada município conta só o PRODES do bioma que ocupa a maior parte dele; o resumo do lote agora diz quanto o outro acrescentaria. O radar continua ajustado só para o Cerrado.
- Resumo público do lote: com um bioma de menos de 10 municípios escondido, os hectares dos outros também somem, porque a subtração o revelaria.
- `scripts/conferir_estado.py`: roda o validador da Dataprev e a comparação com o MapBiomas em todos os municípios de um lote.
- Validador da Dataprev no Maranhão inteiro: as duas camadas passam nos 217 municípios (`docs/exatidao_estado.md`).
- Exatidão nos 124 municípios do Maranhão em que o Cerrado predomina, com todas as propostas até 2024 e sem revisão: resultado misto contra o MapBiomas 2024 (F1 sobe em 45, desce em 60, sem efeito em 19). O ganho de exatidão continua sem prova.

## [1.5.2] - 2026-12-30

Os 705 municípios dos quatro estados foram refeitos com esta correção, e todos têm os mesmos números da 1.5.1.

- Validador da Dataprev rodado em 16 dos 705 municípios: as duas camadas passam em todos (`docs/estado_inteiro.md`).
- Maranhão refeito do zero em outro computador: 216 dos 217 municípios com os mesmos números, e um com 0,01 ha de diferença na área retirada (`docs/estado_inteiro.md`).
- Vídeos: pronúncia de "Dataprev" e do nome do projeto no começo da frase.

### Corrigido

- **`aplicar` parava num município do Maranhão, em outro computador.** A biblioteca geométrica (GEOS 3.14.1) dizia que triângulos inteiros dentro da mancha estavam fora, e a conferência recusava a interseção certa. A checagem final barrou o resultado, e nada errado foi gravado. A sobra apontada por ela agora é medida de novo por uma conta própria.

## [1.5.1] - 2026-12-29

Os 705 municípios dos quatro estados foram refeitos com este código: 704 têm os mesmos números da 1.5.0, e um do Maranhão tem 0,07 ha a mais.

### Corrigido

- **Interseção de reserva:** a conferência da 1.5.0 olhava só o centro de cada triângulo e podia aprovar um resultado errado quando um lado reto cortava o triângulo ao meio. Agora o triângulo inteiro tem de caber nas duas áreas, e a sobra dos que não cabem é medida por duas contas. Achado em revisão, com defeito simulado; não visto em dado real.
- **União que perdia um pedaço:** num município do Maranhão, a biblioteca geométrica perdeu 668 m² ao juntar 19 pedaços de vegetação. A união agora confere se cada pedaço ficou e, se não, refaz por outro caminho. O município ganha 0,07 ha; as porcentagens não mudam.
- O caminho de reserva que divide o mapa em quadrados ficou mais rápido em mapas grandes: as contas caras só entram quando a soma dos quadrados não fecha.
- Textos: regiões, anos e estados que ainda citavam só o Maranhão e o Tocantins; dois totais de `docs/amostra_municipios.md` (5 ha a menos, mesmas porcentagens).

## [1.5.0] - 2026-12-28

### Corrigido

- **A área de vegetação do mapa podia sair maior que a real.** Em casos raros, o recorte rápido do GEOS 3.14.1 devolve o quadrado inteiro no lugar de um pedaço. Num município de Goiás, a vegetação saiu 8.580 ha em vez de 8.265 ha, e uma mancha, 2,54 ha em vez de 0,66 ha. Agora a soma dos pedaços tem de dar a área do mapa, ou o programa para. O Maranhão e o Tocantins foram refeitos inteiros: a perda registrada não mudou em nenhum dos 356 municípios, e a vegetação mudou em um só, do Maranhão (5,55 ha a menos em 55.879 ha, com a mesma porcentagem de perda; é o A7 da amostra). Lagoa do Mato, Santa Maria de Jetibá e os seis vizinhos não mudam.
- **Interseção de reserva:** a conta refeita valia quando dois caminhos concordavam, mas num município do Tocantins, no Linux, dois erravam igual. A checagem final parou o município e nada errado foi gravado. Agora cada resultado é dividido em triângulos, e o programa confere se cada um está dentro das duas áreas.
- `aplicar` parava num município do Piauí por falso alarme: a conferência via uma lasca de 0,4 m² que a subtração do GEOS inventa. Agora ela usa duas contas que não dependem dessa subtração, e vale a pior.

### Adicionado

- **A ponte rodou em 242 municípios de Goiás e em 107 do Piauí**, como ensaio, sem revisão humana. Resultado em `docs/estado_inteiro.md`.
- `scripts/preparar_ponte.py` avisa quando o mapa cobre menos de 95% do limite do município. É o caso de 21 dos 705 rodados.
- `scripts/anos_da_legenda.csv`: ano das imagens lido na legenda, para os mapas em que o metadado não basta (12 de Goiás, 1 do Tocantins e os 224 do Piauí).
- O fluxo "Estado inteiro" roda estados diferentes ao mesmo tempo.

## [1.4.2] - 2026-12-27

### Corrigido

- Checagem de sobra do `aplicar`: na 1.4.1, dois erros iguais da biblioteca geométrica podiam se confirmar e deixar passar vegetação dentro de mancha aceita. Simulado em revisão, não visto em dado real.
- `aplicar` avisa quando a área retirada de uma mancha difere da proposta em mais de 0,1 ha, e confere de novo as interseções que saem vazias.
- `docs/estado_inteiro.md`: no Tocantins, 7 municípios não tinham alerta do DETER, não 8; no Maranhão, a segunda maior diferença entre área aceita e retirada é 0,0014%, não 0,0005%.

## [1.4.1] - 2026-12-27

### Adicionado

- **A ponte rodou nos 139 municípios do Tocantins**, como ensaio, sem revisão humana. Resultado em `docs/estado_inteiro.md`.

### Corrigido

- **`aplicar` podia retirar mais que a área aceita.** O reparo de um contorno inválido às vezes preenchia um furo da mancha; num município do Maranhão, foram 0,61 ha a mais em 10.081,84 ha. O reparo agora tem de manter a área, ou o programa para.
- `aplicar` parava num município real com "feição nova fora da mancha aceita": em casos raros, a interseção do GEOS 3.14.1 devolve um pedaço fora da mancha. Quando a conta não fecha, ela é refeita por outro caminho e só vale o que dois caminhos confirmam.
- Checagem nova: o que é atribuído às manchas não pode passar do que saiu da vegetação.
- `scripts/preparar_ponte.py` baixa o mapa da FBDS mesmo com o arquivo `.cpg` ausente ou com a extensão em maiúsculas.

A perda registrada e as propostas já publicadas não mudam. Em Lagoa do Mato, nenhum contorno tem esse problema.

## [1.4.0] - 2026-12-27

### Corrigido

- **O modo `--estado` tratava como de 2013 mapas que são de 2020**: os refeitos em março de 2023, 14 dos 217 do Maranhão. Neles, a perda registrada publicada na 1.3.0 e na 1.3.1 inclui anos anteriores ao mapa. A regra que infere o ano foi corrigida, a legenda dos 217 mapas foi lida e o estado foi refeito. A perda registrada passa de 1.791.593 para 1.743.067 ha, a mediana, de 3,12% para 2,20%, e as propostas, de 206.464 para 197.413 manchas. Os 12 municípios sorteados, os seis vizinhos e Lagoa do Mato não mudam. Detalhes em `docs/estado_inteiro.md`.

### Adicionado

- `--uf` no modo `--estado` e entrada `uf` no fluxo "Estado inteiro": roda outro estado com mapa na FBDS. Fora do Maranhão, só roda o município com o ano das imagens conferido na própria UF ou informado em `anos.csv`.

## [1.3.1] - 2026-12-26

### Alterado

- **Os 217 municípios do Maranhão foram refeitos do zero com esta versão**, sem nenhuma falha, em 2 h 20 min. A perda registrada é a mesma da 1.3.0. As propostas somam 206.464 manchas (1,98 milhão de ha), com o DETER da Amazônia incluído. Continua sendo ensaio, sem revisão humana. Resultado em `docs/estado_inteiro.md`.

### Corrigido

- `aplicar` confere também, por duas contas à parte, que não sobrou vegetação dentro das manchas aceitas. Na 1.3.0, a conta refeita podia esconder um erro da própria interseção; o caso foi simulado, não visto em dado real.
- O resumo do modo `--estado` não mostra a distribuição de recortes com menos de 10 municípios.

## [1.3.0] - 2026-12-26

### Adicionado

- `scripts/lote_ponte.py --estado`: roda a ponte em todos os municípios do Maranhão, com cálculo em paralelo, um download por vez, retomada após interrupção, falhas isoladas por município, ano das imagens inferido do metadado do mapa e resumo sem nomes. Guia em `docs/estado_inteiro.md`. O `aplicar` do lote é ensaio.
- **A ponte rodou nos 217 municípios do Maranhão**, em 2 h 39 min nos servidores gratuitos do GitHub (`.github/workflows/estado.yml`): 215 na primeira passada e os 2 restantes depois das correções abaixo. Resultado em `docs/estado_inteiro.md`.
- Os testes automáticos passam a rodar também no Windows (a cada envio) e no macOS (a cada versão), e a ponte completa roda dentro do contêiner Docker com um município inventado (`tests/prova_docker.py`).
- `scripts/preparar_ponte.py` baixa também os alertas do DETER da Amazônia; antes, só os do Cerrado.

### Corrigido

- `aplicar` podia parar com "Checagem falhou" por arredondamento, sem gravar nada, em contornos muito recortados ou retiradas muito pequenas. A tolerância agora acompanha o perímetro das manchas (equivale a deslocar o contorno em 0,1 mm). Achado com formas inventadas; não apareceu nos dados reais testados.
- **`aplicar` parava num município real** com "área não conservada na vegetação": a biblioteca geométrica (GEOS 3.14.1) devolvia inteira uma feição que as manchas cobriam por completo. A conta agora é conferida feição por feição e refeita por outro caminho quando não fecha; onde já funcionava, o cálculo é o mesmo. Achado na rodada do estado inteiro; nada errado foi gravado, porque a checagem barrou.
- `scripts/preparar_ponte.py` aceita `pasta_fbds` no YAML, para município que mudou de nome e ainda está com o nome antigo no site da FBDS.
- A ponte avisa quando repara feições inválidas do mapa de referência, diz quanto a área mudou quando dá para medir e registra isso no manifesto da versão. Antes, `diferenca_area_ha` contava a área inteira dessas feições como diferença. Nenhum mapa usado no projeto tinha esse caso.
- Falha da biblioteca geométrica em `inovacar ponte` e `scripts/preparar_ponte.py` vira mensagem de erro, e alerta do DETER sem contorno é ignorado.

## [1.2.2] - 2026-12-24

### Adicionado

- `docs/regiao_contigua.md`, com `scripts/regiao_contigua.py` e `scripts/vizinhos_ibge.py`: a ponte em seis municípios vizinhos, um a um e como uma área só. A 1.2.1 rodou em cinco dos seis e falhou na área unida; com a correção abaixo, todos rodam.

- `scripts/amostra_revisao.py`: sorteia manchas, monta a página só com elas e, a partir das decisões, mede o tempo por mancha e as recusas. Nenhuma medida foi publicada ainda.

### Corrigido

- **`propor` parava com erro interno (`TopologyException`) em algumas áreas**, quando a limpeza de franjas gerava um contorno que cruza a si mesmo. Achado num teste com municípios vizinhos; onde já funcionava, o resultado é o mesmo.
- O solo exposto não aparece mais estourado em branco nos recortes de `scripts/imagens_ponte.py`. "Antes" e "depois" continuam com a mesma curva de cor; os recortes antigos são baixados de novo.
- O README dizia que a ponte processa um município em menos de 5 minutos; dois dos seis vizinhos passaram disso, com até 7 minutos.
- Ctrl+C em `scripts/imagens_ponte.py` para em poucos segundos, sem recorte pela metade.
- `docs/custo.md`: o resumo traz os valores da medição mais nova, os mesmos do fim da seção 4.1.
- `docs/ponte.md`: diz quantas manchas antigas ficam sem imagem por padrão.

## [1.2.1] - 2026-12-24

### Corrigido

- **Uma planilha de decisões antiga devolvia a pendente, sem aviso, manchas já decididas.** A importação agora para e diz quais; `--reabrir` confirma.
- Os CSVs de decisões usam ponto e vírgula, separador das planilhas em português. Os antigos, com vírgula, continuam aceitos.
- Importação recusa coluna repetida e linha com campos a mais, que antes perdiam texto sem aviso.
- `scripts/imagens_ponte.py` sem internet para logo na primeira busca e diz o motivo.

## [1.2.0] - 2026-12-24

Um teste em clone limpo, seguindo só o README, achou os defeitos corrigidos aqui. Os números publicados não mudaram.

### Adicionado

- `scripts/imagens_ponte.py`: imagens "antes" e "depois" só das manchas mostradas na revisão, sem rodar o radar, com a data de cada cena, retomada e resumo de falhas. Em Lagoa do Mato, 100 manchas em cerca de 2,5 min (440 MB baixados, menos de 400 MB de memória).
- `config/modelo_ponte.yaml`, comentado, para rodar a ponte em outro município; sem `arquivo` e `prodes` no YAML, valem caminhos com o nome do arquivo.
- `propor` mostra também a perda só do PRODES consolidado (ha e % da vegetação do mapa), também em `proposta.json`.
- `scripts/exatidao_lote.py` e `docs/exatidao_lote.md`: comparação do mapa com o MapBiomas 2024 e o WorldCover 2021 em nove municípios sorteados, com tudo aplicado e só com o que o aceite em lote permite. O ganho de exatidão continua sem prova.

### Corrigido

- **Um YAML copiado de outro município**, só com nome e código trocados, reaproveitava os arquivos do primeiro e gerava a proposta do município errado. `preparar_ponte.py` e `propor` agora param com erro antes de baixar ou gravar.
- **`epsg` em graus** (por exemplo 4674) dava "0 manchas, 0 ha" sem erro. Agora precisa ser projeção em metros.
- **Na página de revisão, a tecla de decisão podia valer para um cartão fora da tela.** Agora só vale para o cartão destacado e visível.
- Página de revisão mais larga que a tela em celular.
- Radar sem épocas no YAML: `propor` diz o que falta.
- Campo obrigatório faltando no YAML mostra qual é, antes de qualquer download.
- README e `docs/ponte.md`: comandos separados em antes e depois da decisão humana, uso sem ativar o ambiente no PowerShell e aviso de que o wheel não traz `scripts/` nem `config/`.

## [1.1.1] - 2026-12-24

A ponte rodou em 12 municípios sorteados do Maranhão (`docs/amostra_municipios.md`), e o teste achou estes defeitos.

### Corrigido

- **`aplicar` recusava um mapa correto** com "hectares não conservados": a medida perdia área quando as partes de uma feição se encostam. Agora é feita anel por anel; a tolerância não mudou.
- **`aplicar` lento em mapas com um polígono gigante:** de 52 minutos para cerca de 2 no pior caso comparável, com o mesmo mapa.
- **`preparar_ponte.py` parava** com um alerta do DETER que tem parte degenerada, ou sem nenhum alerta na área.
- Nome da pasta da FBDS em municípios com hífen ou apóstrofo.
- Aviso de anos sem PRODES: não afirma mais que faltam dados.

### Adicionado

- `scripts/lote_ponte.py`: sorteia os municípios e roda a ponte em lote, com retomada.

## [1.1.0] - 2026-12-24

A ferramenta passa a levar os alertas oficiais ao mapa de referência, com revisão humana e versões. O radar da 1.0.0 continua, como complemento. O ganho de exatidão do mapa não está provado (`docs/resultados.md`).

### Ponte entre os alertas e o mapa de referência

- `inovacar ponte propor`, `revisar`, `aplicar` e `desfazer`: manchas sem sobreposição a partir de PRODES, DETER e radar; página local de revisão; versões do mapa com conferência de área, histórico e hashes; chamada opcional do validador de bases da Dataprev.
- `scripts/preparar_ponte.py`: baixa os mapas públicos (FBDS e IJSN), o PRODES e o DETER e monta a base de referência.
- Guia em `docs/ponte.md`.
- `scripts/comparar_mapbiomas.py`: compara o mapa antes e depois com o MapBiomas 2024.
- Vídeos do protótipo e do pitch refeitos com a ponte (`video/`).

### Adicionado

- **PRODES da Amazônia** em `inovacar.fontes` (`--bioma amazonia`) e configuração de Itanhangá (MT), para medir o método num terceiro bioma.

### Alterado

- **Leitura alinhada aos ladrilhos do Sentinel-2:** o mosaico lê blocos de 1.024 px alinhados aos COGs, com 16 leituras simultâneas, e não baixa mais o mesmo ladrilho várias vezes. Em Lagoa do Mato inteira, 29 de 139 milhões de valores mudaram, só na SWIR e no NBR, no máximo 0,0003 (`docs/escala.md`, 9.6).
- **Menos memória na detecção:** `ler_mosaico` lê só as bandas pedidas e os dois mosaicos não ficam mais abertos juntos; em Lagoa do Mato o pico da preparação caiu de 1.762 para 1.148 MB, com entradas idênticas.
- **Menos memória no mosaico:** as bandas ficam em 16 bits até o cálculo, feito em pedaços de 256 px.
- **Mosaico por blocos com gravação incremental:** `montar_mosaico` grava cada bloco no disco assim que o calcula (novo `GravadorCOG`) e acumula só as estatísticas de cenas válidas (`ContagemCenas`), em vez de guardar a área inteira em memória. A memória passa a depender de cenas x bloco², não da área; resultado idêntico bit a bit ao anterior. Nova opção `--bloco-px` (padrão 1024) e script `scripts/medir_ram_mosaico.py`.

### Corrigido

- **Memória em áreas que tocam várias quadrículas do Sentinel-2:** cada bloco do mosaico lia e empilhava todas as cenas da busca, inclusive as das quadrículas vizinhas que não o cobrem (236 cenas numa quadrícula inteira). Agora só entram as que têm pixel válido no bloco; resultado idêntico nas duas janelas reais comparadas.

## [1.0.0] - 2026-12-20

### Adicionado

- Produto atual como **união das detecções** 2024 x 2025 e 2024 x 2026, com a época de detecção de cada mancha no mapa, no relatório e na fila de imóveis (subcomando `unir`).
- **Camada de manchas grandes por NBR** (manchas de 12 ha ou mais), unida à camada de NDVI, e calibração em duas etapas.
- **Base de vegetação atualizada** (base menos os indícios, em GeoTIFF COG) e índice de defasagem da base (subcomando `base`).
- **Relatório HTML** para a equipe de análise, com a concordância temporal do produto quando houver `acuracia_temporal.json` (subcomando `relatorio`).
- Opção `--anonimizar` no mapa e no relatório: grava `mapa_anonimo.html`, `relatorio_anonimo.html` e `imoveis_prioridade_anonimizado.csv`, sem código, contorno nem área de imóvel, sem sobrescrever os arquivos completos.
- **Amostragem estratificada** e estimador de acurácia ajustado por área de Olofsson et al. (2014), com painéis antes/depois por ponto (subcomandos `amostrar` e `acuracia-pontos`); teste que reproduz o exemplo numérico do artigo.
- `execucao.json` em cada pasta de época: tempo, pico de memória, área, cenas, versão, commit e argumentos de cada etapa.
- Opção `--ajuste-controle` e diagnóstico de ano atípico (queda de NDVI na vegetação estável), como opção e não como padrão.
- Opção `--limiares` para aplicar em outra área ou época os limiares calibrados em Lagoa do Mato, sem recalibrar.
- Mosaico em cor natural (RGB) e mapa interativo com camadas: base, base atualizada, antes e depois.
- Rodapé de atribuição das fontes de dados no relatório e no mapa.
- Imagem Docker construída na CI e publicada no `ghcr.io` a cada tag.
- Mapa anonimizado de Lagoa do Mato no site do GitHub Pages.
- Subcomando `autorizacoes` (opcional, uso interno, em teste): cruza cada mancha de indício com as autorizações de supressão do Sinaflor/Ibama e classifica em "com autorização registrada", "parcial / a conferir" ou "sem autorização encontrada nas bases consultadas"; `mapa`, `relatorio` e `executar` mostram a classe só com `--com-autorizacoes`. O dado do Sinaflor não é redistribuído.
- Gerador de vídeo: quadros que descobrem sozinhos as camadas do mapa; vídeos v2 do protótipo e do pitch, com números reais e voz sintética (Piper).
- Teste de ponta a ponta da CLI sem internet, com checagem de anonimização.
- Documentos: resultados das rodadas reais (`docs/resultados.md`), experimentos de detecção descartados (`docs/experimentos_deteccao.md`), fontes de dados, licenças e atribuições no README.

### Modificado

- Época atual passa a comparar 2024 (ano da base MapBiomas) com 2026.
- Metodologia reescrita para descrever o que o código faz: produto como união, base em COG, limiares e camada NBR reais, tempo e custo unificados.
- Mensagem clara quando faltam os dados de uma área ("faltam os dados de <area>"), em vez de erro do GDAL.
- Janela pequena (`--janela-km`) sem metade de teste: a CLI avisa e mostra a concordância da área toda, em vez de `None`.
- `resumo.json` grava a origem dos limiares com caminho relativo, sem o caminho da máquina.
- Prioridade "alta" passa a exigir 5 ha ou mais de indício, ou 20% do imóvel e pelo menos 1 ha.

### Corrigido

- Imóvel sem geometria ou com `GeometryCollection` derrubava o cruzamento (BUG-03, BUG-04).
- Perda ligada só pela diagonal sumia na vetorização (BUG-06).
- Seleção de cenas podia descartar todas as cenas de uma tile nublada (BUG-02).
- O total de indício por época no `resumo.json` (`perda_por_epoca_deteccao_ha`) era a soma por imóvel, só dentro de imóveis e com dupla contagem; agora é o total de todos os polígonos, e a soma por imóvel fica em campo separado (BUG-13).
- Acurácia e `detectar` aplicavam limiares diferentes (BUG-12); calibração sem referência escolhia o canto da grade em silêncio (BUG-09); PRODES sem coluna de ano ou com ano nulo (BUG-10, BUG-11).
- Reflectância acima de 3,2767 dava a volta no `int16` (BUG-01); CRS em graus e CRS do mosaico final não conferidos (BUG-07, BUG-08).
- `relatorio --anonimizar` sobrescrevia `relatorio.html` (BUG-E2-01).
- Voz do vídeo lia os acentos como símbolos: o Piper agora recebe o texto em UTF-8.
- Acentos do `ci.yml`; `libexpat1` na imagem Docker.

### Resultados desta versão (de `docs/resultados.md`)

- Lagoa do Mato (MA), validação 2024 x 2025, metade de teste: concordância com o PRODES/INPE 2025 com precisão 0,75, revocação 0,74 e F1 0,75.
- Produto (união) contra o PRODES 2025 mais o PRODES 2026 preliminar, município todo: precisão 0,78, revocação 0,70, F1 0,74.
- Santa Maria de Jetibá (ES), sem recalibrar: F1 0,22 contra uma referência pequena (41,6 ha).

## [0.1.0] - 2026-12-19

Primeira versão pública: o radar roda de ponta a ponta numa janela de 10 km.

### Adicionado

- Pipeline de ponta a ponta: mosaico Sentinel-2 sem nuvem (mediana da estação seca), detecção de indícios de perda por queda de NDVI dentro da vegetação nativa da base, cruzamento com os imóveis do CAR, concordância com o PRODES/INPE e mapa interativo, pela CLI `inovacar`.
- Download das fontes abertas (IBGE, Sicar WFS, PRODES, ESA WorldCover) e configuração das duas áreas: Lagoa do Mato (MA) e Santa Maria de Jetibá (ES).
- MapBiomas Coleção 10 (2024) como base principal de vegetação; WorldCover como teste de sensibilidade.
- Gerador de vídeo narrado automático (Playwright, Piper chamado como programa separado, ffmpeg), com dicionário de pronúncia.
- Página de apresentação no GitHub Pages.
- Metodologia, estimativa de custo e plano de escala (versão 0).
- Estrutura do pacote, licença Apache 2.0, CI (ruff e pytest em Python 3.13 e 3.14) e CD que publica a Release em cada tag `v*`.

### Resultados desta versão

- Janela de 10 km em Lagoa do Mato, metade de teste: concordância com o PRODES/INPE 2025 com precisão 0,96, revocação 0,44 e F1 0,60.

[Não lançado]: https://github.com/beraymundo/inovacar-radar/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/beraymundo/inovacar-radar/releases/tag/v0.1.0
