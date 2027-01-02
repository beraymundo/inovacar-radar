# Ponte: dos alertas de desmatamento ao mapa de referência

O CAR compara o que o produtor declara com um mapa de referência da vegetação. Um mapa feito com imagens de anos atrás não mostra o que mudou depois. A ponte leva os indícios de perda até esse mapa, com uma pessoa decidindo caso a caso:

1. **propor**: junta o PRODES e o DETER (INPE) e, se houver, o radar deste projeto (indícios em imagens Sentinel-2) numa lista de manchas sem sobreposição;
2. **revisar**: gera uma página local, com imagens de duas datas, quando houver, para aceitar ou recusar cada mancha;
3. **aplicar**: cria uma nova versão do mapa, em que o trecho aceito sai de `VEGETACAO_ATUAL` e entra em `AREA_ANTROPIZADA`;
4. **desfazer**: volta à versão anterior.

Uma mancha é um **indício de perda para conferência**. Não indica irregularidade. A decisão é do órgão ambiental.

## Do zero

Instale o projeto como descrito no `README.md`. Exemplo com Lagoa do Mato (MA); para Santa Maria de Jetibá (ES), troque o arquivo de configuração. O pacote `.whl` anexado à Release traz só o programa, sem `scripts/` nem `config/`: para estes passos, use o repositório clonado (ou o código-fonte da Release).

Primeira parte, até a página de revisão:

```bash
# 1. baixa o limite, o mapa de referência, o PRODES e o DETER e monta a base
python scripts/preparar_ponte.py --config config/lagoa_do_mato.yaml

# 2. lista de manchas
inovacar ponte propor  --config config/lagoa_do_mato.yaml

# 3. página de revisão (saidas/lagoa_do_mato/ponte/revisao.html); abra no navegador
inovacar ponte revisar --config config/lagoa_do_mato.yaml
```

**Agora decida na página, use "Exportar decisões (CSV)" e copie o `decisoes.csv` da pasta Downloads para a raiz do projeto.** Se já houver outro arquivo com esse nome em Downloads, o navegador grava o novo como `decisoes (1).csv` ou parecido: confira o nome e a data antes de copiar.

Segunda parte:

```bash
# importa as decisões
inovacar ponte revisar --config config/lagoa_do_mato.yaml --decisoes decisoes.csv

# 4. nova versão do mapa (com --simular, só calcula e mostra)
inovacar ponte aplicar --config config/lagoa_do_mato.yaml --simular
inovacar ponte aplicar --config config/lagoa_do_mato.yaml

# se precisar voltar
inovacar ponte desfazer --config config/lagoa_do_mato.yaml
```

No PowerShell, sem ativar o ambiente, use `.venv\Scripts\python.exe` no lugar de `python` e `.venv\Scripts\inovacar.exe` no lugar de `inovacar`, por exemplo:

```powershell
.venv\Scripts\python.exe scripts\preparar_ponte.py --config config\lagoa_do_mato.yaml
.venv\Scripts\inovacar.exe ponte propor --config config\lagoa_do_mato.yaml
```

`preparar_ponte.py` não sobrescreve arquivos existentes (use `--sobrescrever`). Se o site da FBDS recusar o download, ele diz quais arquivos baixar à mão e onde salvar.

**Imagens para a revisão** (poucos minutos, sem conta e sem API paga), depois de `propor` e antes de `revisar`:

```bash
python scripts/imagens_ponte.py --config config/lagoa_do_mato.yaml
```

Baixa só os recortes das 100 maiores manchas (`--n` muda), do Sentinel-2 público, na estação seca. A imagem "antes" é de junho ou julho de 2024 (`--ano-antes`); para perdas de 2024 ou mais antigas, do ano anterior à perda, com mínimo de 2018 (`--antes-fixo` desliga). A "depois" é do ano mais recente com a seca encerrada (`--ano-depois`). O cartão mostra a data de cada imagem. As duas imagens usam a mesma curva de cor, que mantém a textura do solo claro (recortes feitos por versão anterior são baixados de novo). Ctrl+C para em poucos segundos; rode de novo para continuar de onde parou. Os motivos das falhas ficam em `recortes/resumo.json`, na pasta da ponte. Manchas fora das baixadas ficam "sem imagem", e pode haver nuvem que a máscara não pegou.

**O radar é opcional.** Sem ele, a ponte roda só com as fontes oficiais. Para tê-lo, baixe os dados e rode as épocas e o `unir` como no `README.md`. Se a área já tiver os mosaicos do radar (`--com-rgb` na época `atual`), a página usa os mosaicos no lugar dos recortes.

Para usar o seu próprio mapa, passe `--base arquivo.gpkg` (camadas `VEGETACAO_ATUAL` e `AREA_ANTROPIZADA`) a `propor` e `aplicar`, e informe `--desde` com o ano seguinte ao das imagens dele.

## Outro município

Copie `config/modelo_ponte.yaml` para `config/<nome_curto>.yaml` e preencha os campos; os comentários dizem como achar o código IBGE, escolher o fuso UTM e conferir o ano das imagens na legenda do mapa da FBDS. O nome do arquivo define as pastas, e o modelo não traz caminhos. Não copie o YAML de um exemplo trocando só o nome e o código: os caminhos dele são do outro município, e o programa para com erro.

O `epsg` precisa ser uma projeção em metros. Ao terminar, o `propor` mostra o total das manchas e, numa linha à parte, só o PRODES consolidado (até o ano anterior a `prodes_preliminar_desde`), em hectares e em % da vegetação do mapa.

## O que a analista decide

A pergunta de cada cartão é sobre o estado de hoje: **na imagem mais recente, a vegetação natural sumiu dentro do contorno?** Não é "mudou entre as duas imagens?". O mapa de referência é mais antigo que as imagens: numa perda antiga, as duas podem já mostrar a área aberta, e isso confirma a perda. Quando as duas imagens podem ser posteriores à perda, o cartão avisa, e escolher o motivo "sem mudança visível" abre uma confirmação: "A área está aberta nas duas" (a mancha fica aceita) ou "Há vegetação nas duas" (recusada, com o motivo `sem_mudanca_visivel`). Os códigos de motivo e o CSV não mudaram.

Para cada mancha: **aceitar**, **recusar** (com motivo: sem mudança visível, a vegetação voltou, fogo sem corte, limite errado, outro) ou deixar pendente. Nada é aplicado sem decisão. Importar um CSV que devolveria manchas já decididas a pendente é recusado, a não ser com `--reabrir`. Não há "aceitar tudo" na linha de comando.

Avisos que acompanham as manchas:

- só o radar sustenta o indício (nenhuma fonte oficial);
- alerta do DETER ainda sem PRODES;
- PRODES preliminar;
- perda antiga (nenhuma fonte a registra nos 2 anos antes do dia em que a proposta foi gerada): a vegetação pode ter voltado, confira a imagem. Essas ficam fora do aceite em lote na página. Um CSV feito à mão pode trazê-las aceitas em lote: a importação aceita, mas avisa quantas são.

No campo de responsável e de motivo, use apelido ou setor. Não escreva nome, CPF ou código de imóvel. Uma mancha decidida pode ser reaberta importando o CSV com `situacao=pendente`.

## Site interno para várias pessoas (`ponte servir`)

A mesma página de revisão, servida por um computador do órgão, para vários analistas ao mesmo tempo. Usa o servidor da biblioteca padrão do Python.

```bash
inovacar ponte servir --config config/lagoa_do_mato.yaml
```

```text
opções: --pasta ...  --endereco 127.0.0.1  --porta 8765  --lote 20  --reserva-horas 2  --ordem area|aprendizado  --links-simples
```

O comando mostra dois links, cada um com um código aleatório novo a cada vez que ele é iniciado:

- **Analistas:** a pessoa entra com um apelido ou setor (2 a 30 caracteres) e recebe um lote das maiores manchas pendentes.
- **Quem coordena:** o painel, com o botão de importar. Não repasse este link.

**Não há senha.** Quem tem o link entra, com o apelido que quiser. O padrão é `127.0.0.1`, que só atende o próprio computador. Com outro endereço (o IP do computador na rede, ou `0.0.0.0`), qualquer pessoa da rede com o link entra e decide, e a conexão é HTTP, sem cifra. Em produção, o acesso precisa ficar atrás do login do órgão.

Para um teste, `--links-simples` troca os códigos por endereços fáceis de digitar: `/analista` e `/painel`. Sem o código, qualquer pessoa que alcance o computador pela rede entra, decide e importa.

Como o trabalho é dividido:

- Cada mancha do lote fica reservada para quem a recebeu, para duas pessoas não revisarem a mesma. A reserva expira depois de `--reserva-horas` sem a pessoa decidir ou recarregar a página.
- "Pegar mais" traz outro lote e tira da tela as já decididas. Para com três lotes pendentes.
- No celular aparece uma mancha por vez: um toque na imagem alterna antes e depois, e a próxima pendente vem depois de cada decisão. Filtros e totais ficam em "Opções".
- Mancha sem imagem continua podendo ser decidida, com o aviso no cartão.

**Onde as decisões ficam.** Cada uma é gravada na hora em `decisoes_servidor.csv`, na pasta da ponte, no mesmo formato que `ponte revisar --decisoes` aceita, com a data do servidor. Elas chegam à proposta quando quem coordena usa "Importar as decisões agora" ou quando o comando é encerrado com Ctrl+C; a importação é a mesma do CSV, e o arquivo usado é guardado como `decisoes_servidor_importado_<data>.csv`. Se a janela for fechada de outro jeito, o arquivo continua lá: o próximo `servir` o retoma, ou importe-o com `revisar --decisoes`. **O site nunca altera o mapa:** a versão nova só sai de `ponte aplicar`.

Depois de importada, uma decisão só muda com `ponte revisar --decisoes ... --reabrir`. Se uma mancha for decidida por fora (CSV ou página local) depois de decidida no site e antes da importação, vale a mais nova. Não rode `propor --atualizar` ou `--refazer` com o servidor no ar: importe e encerre antes.

**Painel** (`/painel`, depois do código): manchas pendentes, aceitas e recusadas, com hectares; decisões por analista; tempo mediano por mancha (intervalo entre duas decisões seguidas da mesma pessoa, sem o aceite em lote e sem pausas de mais de 10 minutos); e a taxa de recusa por fonte, idade da perda e tamanho, além dos motivos. Com menos de 10 decisões, aparece só a contagem. O aceite em lote fica fora das taxas, porque ninguém olhou mancha por mancha.

**`--ordem aprendizado`** entrega primeiro as manchas dos grupos (fonte principal e idade da perda) com menor taxa de recusa, entre os que já têm 10 decisões ou mais. Grupo com menos decisões que isso conta com a taxa geral, então fica antes dos que são recusados acima da média. No empate, vale a área. Muda só a ordem: nada é aceito nem recusado sozinho. A taxa de recusa diz onde as pessoas discordaram do indício nesta revisão, e não mede a qualidade da fonte.

O que ele **não** faz: não tem login, usuários nem permissões; não foi testado em uso real por uma equipe, nem em produção; não tem HTTPS; e não tem ligação com o Sicar.

## Formato de saída

Tudo fica em `saidas/<area>/ponte/`:

| Arquivo | Conteúdo |
|---|---|
| `proposta.gpkg` | uma linha por mancha: fontes, datas, hectares dentro da vegetação, avisos e decisão |
| `proposta.json` | parâmetros, arquivos de entrada (com sha256) e descartes |
| `revisao.html`, `decisoes_modelo.csv` | revisão pela página ou por planilha |
| `decisoes_log.csv` | todas as decisões importadas |
| `decisoes_servidor*.csv` | decisões tomadas pelo `ponte servir` (a importar e já importadas) |
| `versoes/vNNNN/base.gpkg` | o mapa de cada versão, em SIRGAS 2000 (EPSG:4674); `v0000` é a base de entrada normalizada |
| `versoes/vNNNN/manifesto.json` | manchas aplicadas, áreas, conferências e hashes |
| `historico.json` | o que foi aplicado e desfeito, em ordem |
| `medidas.json`, `execucao.json` | números da proposta e da aplicação; tempo e memória |

Cada versão é recalculada a partir da base original e das manchas aceitas, e o arquivo de entrada nunca é alterado. Antes de gravar, o programa confere que a área retirada de um lado é a mesma acrescentada do outro (descontado o que já era área antropizada) e que as demais camadas não mudaram.

Opcionalmente, `aplicar --validador <caminho do validator.py>` passa a versão pelo validador de bases do Sicar publicado pela Dataprev (`Rural-Environmental-Registry/geo-dataset-readiness`, GPL-3.0). Ele é um programa à parte: não faz parte deste repositório.

## Fontes e licenças

| Fonte | Uso | Termos |
|---|---|---|
| PRODES e DETER, INPE (TerraBrasilis) | alertas | CC BY-SA 4.0; o que derivar deles segue a mesma licença |
| FBDS, mapeamento em alta resolução (imagens de 2013) | base de Lagoa do Mato | sem licença nomeada; os metadados dizem "Restrições Legais: Irrestrito" |
| IJSN, uso do solo do ES 2019-2020, via Geobases | base de Santa Maria de Jetibá | "Public Domain (PD)" no metadado |
| IBGE | limite municipal | ver `docs/dados.md` |

## Limites

- **Não detecta regeneração.** A ponte só retira vegetação.
- **As imagens só cobrem as épocas baixadas.** A perda pode ser anterior à imagem "antes" ou posterior à imagem "depois"; nesses casos, a imagem sozinha não mostra a mudança.
- **A maioria das manchas fica sem imagem se ninguém pedir mais.** Por padrão, só as 100 maiores têm. Em Lagoa do Mato, elas somam 63% da área proposta. Ali, 1.114 das 1.741 têm aviso de perda antiga e precisam ser vistas uma a uma; só 59 delas estão entre as 100 maiores, e as outras 1.055 ficam sem imagem. `--n` aumenta o número, mas o tempo com todas não foi medido. Sem conferência, elas ficam pendentes e o mapa não muda ali.
- **As decisões marcadas na página ficam no navegador até serem exportadas** (e a exportação precisa ser importada com `revisar --decisoes` para valer). Limpar os dados do navegador apaga o que não foi exportado. Para recomeçar do zero, use uma `--pasta` nova: na mesma pasta, decisões antigas do navegador podem reaparecer. Depois de importar, rode `revisar` de novo: a página antiga continua avisando que há decisões não importadas.
- **Processar município a município perde pedaços pequenos na divisa.** Um alerta cortado pelo limite é descartado do lado em que ficar com menos de 1 ha. Em seis municípios vizinhos isso somou 21,6 ha (0,02%). Processar a região como uma área só evita a perda (`docs/regiao_contigua.md`).
- **As fontes têm escalas diferentes.** O PRODES tem escala nominal de 1:75.000, e o mapa da FBDS, de 1:25.000. A atualização pode trazer um contorno menos fino que o do mapa. A pessoa pode recusar a mancha por "limite errado", mas a ferramenta não edita contornos.
- **`AREA_ANTROPIZADA` é uma simplificação nas bases de demonstração.** Reúne tudo o que já era antropizado na data do mapa, antes ou depois de 2008, inclusive silvicultura. Numa base oficial, a área consolidada até 2008 fica em camada própria.
- **O ganho de exatidão do mapa final não está provado, e o tempo de revisão de uma analista não foi medido.** As conferências do programa garantem que a conta fecha, não que o alerta está certo. Uma comparação com o MapBiomas 2024 em Lagoa do Mato, que não é verdade de campo, quase não mudou no mapa inteiro (F1 de 0,843 para 0,841, com todas as propostas até 2024 aplicadas sem revisão). Nos 124 municípios do Maranhão em que o Cerrado predomina, o resultado foi misto (F1 sobe em 45, desce em 60, sem efeito em 19); ver `docs/exatidao_estado.md` e, para o aceite em lote, `docs/exatidao_lote.md`.
- **Não separa desmatamento autorizado de não autorizado.** O mapa registra cobertura, não regularidade.
- **Não sabemos se o Sicar usa estes mapas.** Eles são públicos e servem para demonstrar o caminho com dados reais.
- **A base é parcial:** só as duas camadas. As demais camadas exigidas pelo validador não são criadas. Com uma base completa, elas passam sem alteração.
- O radar é um indício próprio, com erros; rodou onde o MapBiomas 2024 via vegetação nativa, e não sobre o mapa de referência.
- O `preparar_ponte.py` baixa o DETER do Cerrado e o da Amazônia, os que há no servidor aberto do INPE; nos demais biomas a ponte segue sem essa fonte.
- Em município de divisa entre biomas, ele baixa só o PRODES do bioma informado no YAML: para incluir a perda no outro, acrescente `segundo_bioma: caatinga` (ou o bioma do caso). O DETER continua só do primeiro.
- **O ano das imagens do mapa vem do YAML, e nada o confere.** Com o ano errado, a ponte propõe perdas anteriores ao mapa. No Maranhão, parte dos mapas da FBDS é de 2013 e parte, de 2020: confira a legenda.
- **Na Amazônia, o PRODES só registra o primeiro corte.** Uma área já marcada não volta a aparecer; ausência de proposta não quer dizer que não houve perda.
- Testado por município e numa área unida de seis municípios (1,08 milhão de hectares, pico de 2,9 GB de memória). As duas camadas são carregadas na memória. Os 217 municípios do Maranhão rodaram um a um (`docs/estado_inteiro.md`); o estado como uma área só não foi testado.
