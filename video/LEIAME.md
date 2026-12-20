# Vídeo sem pessoa (VT1)

Cadeia: roteiro YAML -> captura das telas HTML com o Chrome instalado (Playwright, `channel="chrome"`, perfil temporário, sem `playwright install`) -> voz Piper local -> ffmpeg (do `imageio-ffmpeg`) -> mp4 1920x1080 H.264 + AAC.

Instalar (só na .venv): `.venv\Scripts\python.exe -m pip install -r video\requirements.txt`
Modelo de voz: `ferramentas\piper\pt_BR-faber-medium.onnx` (+ `.json`), baixado de huggingface.co/rhasspy/piper-voices.

Rodar: `.venv\Scripts\python.exe video\gerar_video.py video\roteiro_demo.yaml -o video\saida\demo.mp4 --legenda`
Teste de vozes: `.venv\Scripts\python.exe video\narrar.py` (grava em `video\saida\teste_voz\`).

Cena do roteiro: `html` (arquivo relativo ao roteiro ou URL), `texto` (narração), `js_passos` (JS executado entre capturas, p.ex. navegar num mapa folium/Leaflet; a cena divide o tempo entre as capturas), `espera_ms`, `pausa`. A duração da cena é a da narração mais `pausa` (0,6 s). `--legenda` queima o texto narrado na imagem.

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
