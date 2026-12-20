"""Gera um mapa folium sintético (polígonos inventados) para testar js_passos."""
from pathlib import Path

import folium

SAIDA = Path(__file__).resolve().parent / "saida" / "mapa_demo.html"


def gerar(saida: Path = SAIDA) -> Path:
    """Mapa com 3 polígonos fictícios; a variável JS `mapa` fica global para o zoom/pan."""
    m = folium.Map(location=[-15.0, -47.5], zoom_start=6, tiles="OpenStreetMap",
                   control_scale=True)
    areas = [
        ("Área A (fictícia)", [[-14.8, -47.8], [-14.8, -47.4], [-15.1, -47.4], [-15.1, -47.8]],
         "#2e7d32"),
        ("Área B (fictícia)", [[-15.3, -47.3], [-15.3, -46.9], [-15.6, -46.9], [-15.6, -47.3]],
         "#c62828"),
        ("Área C (fictícia)", [[-14.5, -47.2], [-14.5, -46.8], [-14.8, -46.9]], "#1565c0"),
    ]
    for nome, pts, cor in areas:
        folium.Polygon(pts, color=cor, fill=True, fill_opacity=0.45, tooltip=nome).add_to(m)
    saida.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(saida))
    # expõe o mapa com nome fixo para js_passos
    html = saida.read_text(encoding="utf-8")
    html = html.replace("</script>\n</html>", f"window.mapa = {m.get_name()};\n</script>\n</html>")
    saida.write_text(html, encoding="utf-8")
    return saida


if __name__ == "__main__":
    print(gerar())
