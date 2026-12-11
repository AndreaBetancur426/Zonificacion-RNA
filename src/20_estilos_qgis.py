"""
Paso 20 - Estilos QGIS (.qml) para los rásters categóricos.

Genera archivos .qml de simbología 'paletted' (valores únicos) con etiqueta y
color por clase, para Givoni Mod y Köppen. En QGIS: clic derecho en la capa ->
Propiedades -> Simbología -> Estilo (abajo) -> Cargar estilo -> elegir el .qml.
(El Givoni original se retiró del flujo; se usa solo el Givoni modificado.)

El .qml se guarda junto al raster y con su MISMO nombre base, así QGIS puede
aplicarlo automáticamente al cargar la capa (estilo por defecto).

    python src/20_estilos_qgis.py
"""

import config  # primero: fija PROJ/GDAL

import pandas as pd

# --- Givoni Mod (paso 19): color por código (paleta del paso 19) ---
GIVONI_MOD_COLORES = {
    1: "#081d58", 2: "#253494", 3: "#225ea8", 4: "#1d91c0", 5: "#41b6c4",
    6: "#7fcdbb", 7: "#c7e9b4", 8: "#edf8b1", 9: "#ffffcc", 10: "#2ca25f",
    11: "#fee391", 12: "#99d8c9", 13: "#fe9929", 14: "#d95f0e", 15: "#e31a1c",
    16: "#6a51a3",
}

# --- Köppen: (código, color, etiqueta) del paso 16 ---
KOPPEN = {
    1: ("#0000fe", "Af - Selva tropical"),
    2: ("#0077ff", "Am - Monzón tropical"),
    3: ("#46a9fa", "Aw - Sabana tropical"),
    4: ("#fe0000", "BWh - Desierto cálido"),
    5: ("#ff9695", "BWk - Desierto frío"),
    6: ("#f5a300", "BSh - Estepa cálida"),
    7: ("#ffdb63", "BSk - Estepa fría"),
    8: ("#c6ff4e", "Cfa - Templado húmedo, verano caluroso"),
    9: ("#66ff33", "Cfb - Templado húmedo, verano cálido"),
    10: ("#33c700", "Cfc - Templado húmedo, verano frío"),
    11: ("#96ff96", "Cwa - Templado inv. seco, verano caluroso"),
    12: ("#63c764", "Cwb - Templado inv. seco, verano cálido"),
    13: ("#329633", "Cwc - Templado inv. seco, verano frío"),
    14: ("#ffff00", "Csa - Templado verano seco, caluroso"),
    15: ("#c6c700", "Csb - Templado verano seco, cálido"),
    16: ("#969600", "Csc - Templado verano seco, frío"),
    17: ("#b2b2b2", "ET - Tundra"),
    18: ("#666666", "EF - Hielo perpetuo"),
}


def escribir_qml(ruta_qml, entradas):
    """entradas: lista de (valor:int, color_hex:str, etiqueta:str)."""
    filas = "\n".join(
        f'          <paletteEntry value="{v}" color="{c}" '
        f'label="{_xml(lab)}" alpha="255"/>'
        for v, c, lab in entradas
    )
    qml = f'''<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.0" styleCategories="Symbology">
  <pipe>
    <rasterrenderer type="paletted" band="1" opacity="1">
      <colorPalette>
{filas}
      </colorPalette>
    </rasterrenderer>
  </pipe>
</qgis>
'''
    ruta_qml.write_text(qml, encoding="utf-8")
    print(f"  {ruta_qml.name} ({len(entradas)} clases)")


def _xml(s):
    """Escapa caracteres especiales para el atributo XML."""
    return (str(s).replace("&", "&amp;").replace('"', "&quot;")
            .replace("<", "&lt;").replace(">", "&gt;"))


def main():
    # ----- Givoni Mod (16 zonas) -----
    ley = pd.read_csv(config.GIVONI_MOD_DIR / "givoni_mod_leyenda.csv")
    entradas_g = [
        (int(r.codigo), GIVONI_MOD_COLORES[int(r.codigo)], f"{r.zona} - {r.estrategia}")
        for r in ley.itertuples()
    ]
    print("Givoni Mod:")
    # un .qml por cada raster (mismo nombre base -> estilo por defecto en QGIS)
    for tif in sorted(config.GIVONI_MOD_DIR.glob("givoni_mod_*.tif")):
        escribir_qml(tif.with_suffix(".qml"), entradas_g)

    # ----- Köppen -----
    entradas_k = [(v, c, lab) for v, (c, lab) in sorted(KOPPEN.items())]
    print("Köppen:")
    escribir_qml(config.KOPPEN_TIF.with_suffix(".qml"), entradas_k)

    print("Listo. En QGIS el estilo se aplica solo al cargar el raster\n"
          "(o: Propiedades > Simbología > Cargar estilo > elegir el .qml).")


if __name__ == "__main__":
    main()
