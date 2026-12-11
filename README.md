# Zonificación bioclimática de Colombia

Pipeline reproducible para la zonificación bioclimática de Colombia (1991–2020)
y su reducción mediante clustering y una red neuronal MLP.

## Qué hace

1. **Precipitación**: normal CHIRPS corregida con estaciones IDEAM (EQM) +
   regression kriging con DEM SRTM.
2. **Temperatura y humedad relativa**: regression kriging de normales IDEAM.
3. **Clasificación Köppen-Geiger** con convención estacional regionalizada por
   zonas geográficas (época seca/lluviosa según región natural y subzona).
4. **Clasificación bioclimática de Givoni modificada** (16 zonas); el raster
   anual es la moda mensual por píxel.
5. **Zonificación bioclimática** = intersección Köppen × Givoni (38 combinaciones).
6. **Reducción de zonas**: clustering jerárquico de Ward sobre perfiles
   climáticos (36 variables mensuales, z-score) → 10 superzonas.
7. **Red neuronal MLP** (PyTorch): aprende las superzonas a partir del clima,
   con validación espacial por bloques. Accuracy 0.89, F1 macro 0.79 en test.

## Estructura

- `src/` — scripts numerados en orden de ejecución (ver `docs/documentacion_codigo.md`).
- `docs/` — documentación completa del pipeline, paso por paso.
- `outputs/` — mapas exportados (PNG).
- `data/` — **no incluida en el repo**: insumos y resultados se generan
  localmente. El único insumo tabular incluido es
  `data/raw/regimen_estacional_zonas.csv` (régimen seco/lluvioso por zona).

## Requisitos

Entorno conda (Python 3.12) con: `rioxarray`, `geopandas`, `rasterio`,
`xarray`, `numpy`, `pandas`, `scipy`, `scikit-learn`, `matplotlib`, `pykrige`,
`earthengine-api`, `torch` (CPU).

Los datos de entrada (CHIRPS vía Google Earth Engine, normales IDEAM, SRTM,
cartografía DANE) se descargan dentro del propio pipeline o se indican en la
documentación.
