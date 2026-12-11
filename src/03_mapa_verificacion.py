"""
Paso 03 - Mapas de verificación (un PNG por mapa).

Guarda en outputs/:
  - CHIRPS crudo anual y precipitación corregida anual (misma escala).
  - Temperatura media anual (pisos térmicos).

    python src/03_mapa_verificacion.py
"""

import config  # primero: fija PROJ/GDAL

import matplotlib
matplotlib.use("Agg")  # backend sin ventana
import matplotlib.pyplot as plt
import numpy as np
import rioxarray


def abrir(path):
    da = rioxarray.open_rasterio(path, masked=True).squeeze()
    extent = [float(da.x.min()), float(da.x.max()),
              float(da.y.min()), float(da.y.max())]
    return da, extent


def main():
    crudo, ext_c = abrir(config.DATA_PROCESSED / "normales_chirps_recortadas"
                         / "normal_chirps_1991_2020_00_anual.tif")
    corr, ext_k = abrir(config.PRECIP_FINAL_DIR / "precip_c_00_anual.tif")

    # Escala de color común para comparar de forma justa.
    vmax = float(np.nanmax([np.nanmax(crudo.values), np.nanmax(corr.values)]))

    datos = [
        (crudo, ext_c, "CHIRPS crudo", "CHIRPS_normal.png"),
        (corr, ext_k, "Corregido (EQM + kriging)", "PCP_corregido.png"),
    ]

    for da, ext, titulo, nombre in datos:
        fig, ax = plt.subplots(figsize=(8, 8))

        im = ax.imshow(da.values, cmap="YlGnBu", origin="upper",
                       extent=ext, vmin=0, vmax=vmax)
        ax.set_title(titulo)
        ax.set_xlabel("Longitud")
        ax.set_ylabel("Latitud")
        ax.set_aspect("equal")

        fig.colorbar(im, ax=ax, label="Precipitación anual (mm)", shrink=0.7)
        fig.suptitle("Precipitación anual 1991-2020, Colombia")

        destino = config.OUTPUTS / nombre
        fig.savefig(destino, dpi=100, bbox_inches="tight")
        plt.close(fig)

    # --- Mapa de temperatura media anual (pisos térmicos) ---
    temp, ext_t = abrir(config.TEMP_FINAL_DIR / "temp_00_anual.tif")
    fig, ax = plt.subplots(figsize=(8, 8))
    im = ax.imshow(temp.values, cmap="turbo", origin="upper", extent=ext_t)
    ax.set_title("Temperatura media anual 1991-2020, Colombia")
    ax.set_xlabel("Longitud")
    ax.set_ylabel("Latitud")
    ax.set_aspect("equal")
    fig.colorbar(im, ax=ax, label="Temperatura media anual (°C)", shrink=0.7)
    fig.savefig(config.OUTPUTS / "TEMP_media_anual.png", dpi=100,
                bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
