# Vídeo sem pessoa (VT1)

Cadeia: roteiro YAML -> captura das telas HTML com o Chrome instalado (Playwright, `channel="chrome"`, perfil temporário, sem `playwright install`) -> voz Piper local -> ffmpeg (do `imageio-ffmpeg`) -> mp4 1920x1080 H.264 + AAC.

Instalar (só na .venv): `.venv\Scripts\python.exe -m pip install -r video\requirements.txt`
Modelo de voz: `ferramentas\piper\pt_BR-faber-medium.onnx` (+ `.json`), baixado de huggingface.co/rhasspy/piper-voices.

Rodar: `.venv\Scripts\python.exe video\gerar_video.py video\roteiro_demo.yaml -o video\saida\demo.mp4 --legenda`
Teste de vozes: `.venv\Scripts\python.exe video\narrar.py` (grava em `video\saida\teste_voz\`).

Cena do roteiro: `html` (arquivo relativo ao roteiro ou URL), `texto` (narração), `js_passos` (JS executado entre capturas, p.ex. navegar num mapa folium/Leaflet; a cena divide o tempo entre as capturas), `espera_ms`, `pausa`. A duração da cena é a da narração mais `pausa` (0,6 s). `--legenda` queima o texto narrado na imagem.

## Voz
Escolhida: Piper `pt_BR-faber-medium` (licença do conjunto de dados CC0, ver `ferramentas\piper\MODEL_CARD`; o motor piper-tts é MIT/GPL conforme versão, conferir antes de redistribuir o código). Alternativa: SAPI Maria (`--motor sapi`; é voz da Microsoft instalada no Windows, uso local, sem redistribuir o áudio como produto de voz). Teste de 1 frase: Piper 7,9 s, Maria 11,5 s. Nota: a avaliação de naturalidade e pronúncia de siglas não foi ouvida por quem implementou; confirmar de ouvido em `video\saida\teste_voz\`.
