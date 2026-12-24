# Vídeo sem pessoa (VT1)

Cadeia: roteiro YAML -> captura das telas HTML com o Chrome instalado (Playwright, `channel="chrome"`, perfil temporário, sem `playwright install`) -> voz Piper local -> ffmpeg (do `imageio-ffmpeg`) -> mp4 1920x1080 H.264 + AAC.

Instalar (só na .venv): `.venv\Scripts\python.exe -m pip install -r video\requirements.txt`
Modelo de voz: `ferramentas\piper\pt_BR-faber-medium.onnx` (+ `.json`), baixado de huggingface.co/rhasspy/piper-voices.

Rodar: `.venv\Scripts\python.exe video\gerar_video.py video\roteiro_demo.yaml -o video\saida\demo.mp4 --legenda`
Teste de vozes: `.venv\Scripts\python.exe video\narrar.py` (grava em `video\saida\teste_voz\`).

Cena do roteiro: `html` (arquivo relativo ao roteiro ou URL), `texto` (narração), `js_passos` (JS executado entre capturas, p.ex. navegar num mapa folium/Leaflet; a cena divide o tempo entre as capturas), `espera_ms`, `pausa`. A duração da cena é a da narração mais `pausa` (0,6 s). `--legenda` queima o texto narrado na imagem.

## Vídeos com a ponte
Variáveis: `INOVACAR_VALIDADOR` (caminho do `validator.py` publicado pela Dataprev, programa à parte, GPL-3.0, não versionado) e `INOVACAR_MANCHA_PRELIMINAR`, `INOVACAR_MANCHA_ANTIGA` (perda antiga com o terreno ainda aberto) e `INOVACAR_MANCHA_VOLTOU` (perda antiga em que a vegetação voltou), ids da sua proposta que não são versionados. As três manchas precisam estar entre as 100 maiores. Só uma tarefa pesada por vez.

Protótipo, de uma cópia do projeto com os dados e sem `saidas\lagoa_do_mato\atual` (com os mosaicos, a página ignora os recortes) e sem `saidas\lagoa_do_mato\ponte`. As imagens da abertura saem dos mesmos recortes dos cartões; `INOVACAR_TRAVA` aponta a trava do projeto principal.

1. `python video\gravar_ponte_v121.py preparar`: roda `propor` e `imagens_ponte.py` (guarda saída e tempo) e gera a página.
2. `python video\gravar_ponte_v121.py centro`: grava a página real e roda importar, aplicar e desfazer.
3. `python video\gravar_ponte_v121.py quadros`: gera as telas paradas em `video\saida\quadros_v121\` (`actions.png` é reaproveitada se existir).
4. `python video\gerar_video.py video\roteiros\prototipo_v121.yaml -o video\saida\prototipo_v121_r6.mp4 --legenda`

O vídeo da v1.1.0 (`roteiros\prototipo_ponte.yaml`) continua saindo do `gravar_ponte.py`, com a `ponte_demo`, os mosaicos e as variáveis `INOVACAR_MANCHA_PRELIMINAR`, `INOVACAR_MANCHA_ANTIGA` e `INOVACAR_MANCHA_RECENTE`.

Pitch (`video\saida\pitch_v121_r6.mp4`), depois dos passos 1 a 3 do `gravar_ponte_v121.py` (usa os recortes, `actions.png` e a saída do aplicar; os slides s1 e s4 usam as imagens de `quadros_v121`):

1. `python video\gravar_pitch_ponte.py`: grava o trecho da página real em `ponte_gravacao_pitch` (renomeie a pasta antiga antes) e monta o quadro do validador.
2. `python video\gerar_video.py video\roteiros\pitch_ponte.yaml -o video\saida\pitch_v121_r6.mp4 --legenda`

Conferir: `python video\transcrever.py <mp4>` e olhar quadros extraídos com o ffmpeg (`-ss`). Cena com `clipe:` usa um mp4 pronto (1080p, com áudio), sem `texto` nem legenda própria do gerador.

## Voz e licenças
- Motor: Piper (`piper-tts` 1.9.2, repositório oficial OHF-voice/piper1-gpl), licença **GPL-3.0-or-later** (conferida nos metadados do pacote e no arquivo COPYING instalado). As versões antigas (rhasspy/piper) eram MIT, mas a versão atual é GPL.
- Para o código do repositório (Apache 2.0) não importar a biblioteca, `narrar.py` chama o Piper só como programa separado (`python -m piper -m modelo -f saida.wav`, texto pela entrada padrão). Nada de `import piper`. Não incluir o `piper-tts` no pacote/distribuição do repositório; é ferramenta opcional do gerador de vídeo (`video\requirements.txt`). Observação: a conclusão jurídica de que chamar como processo separado evita a obrigação da GPL é a interpretação usual (agregação), não é parecer jurídico.
- Voz: `pt_BR-faber-medium`, conjunto de dados **CC0** (ver `ferramentas\piper\MODEL_CARD`); o modelo vem de huggingface.co/rhasspy/piper-voices e não é versionado.
- Alternativa: SAPI Maria (`--motor sapi`; voz da Microsoft instalada no Windows, uso local, sem redistribuir o áudio como produto de voz).
- Teste de 1 frase: Piper 7,9 s, Maria 11,5 s. A naturalidade e a pronúncia não foram ouvidas por quem implementou; confirmar de ouvido em `video\saida\teste_voz\`.

## Pronúncia
`pronuncia.yaml` (chave -> fala) é aplicado só ao texto da voz, por palavra inteira e sensível a maiúsculas; a legenda (`--legenda`) mostra o texto original. Editar o arquivo para ajustar siglas (CAR, Sicar, PRODES, NDVI, MapBiomas, COG, GeoTIFF, WMS etc.). A pronúncia escolhida ainda não foi ouvida.

## Mapa (js_passos)
`python video\gerar_mapa_demo.py` cria `saida\mapa_demo.html` (folium, polígonos inventados; o mapa fica em `window.mapa`). `video\roteiro_mapa.yaml` faz zoom e pan com `js_passos`; `python video\gerar_video.py video\roteiro_mapa.yaml -o video\saida\demo_mapa.mp4 --legenda` gera a cena de cerca de 5 s. O mapa de demonstração usa tiles do OpenStreetMap (precisa de internet ao capturar).

## Testes
`.venv\Scripts\python.exe -m pytest video\tests -q` (partes puras: roteiro, pronúncia, durações; sem internet, Chrome ou Piper).
