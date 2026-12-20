# Imagem enxuta do InovaCAR. rasterio e geopandas vêm de wheels do PyPI (sem compilar GDAL).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# libexpat1: exigida pelo GDAL embutido nas wheels do rasterio/pyogrio (falta na imagem slim).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libexpat1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install .

# Usuário sem privilégios. A raiz do projeto é /trabalho: o código a deduz como a
# pasta-mãe da pasta do YAML (/trabalho/config/x.yaml), então dados e saídas ficam ao lado.
RUN useradd --create-home --uid 1000 inovacar \
    && mkdir -p /trabalho/config /trabalho/dados /trabalho/saidas \
    && chown -R inovacar:inovacar /trabalho
USER inovacar
WORKDIR /trabalho
VOLUME ["/trabalho/config", "/trabalho/dados", "/trabalho/saidas"]

ENTRYPOINT ["inovacar"]
CMD ["--help"]
