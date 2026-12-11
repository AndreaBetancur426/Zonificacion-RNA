"""
mapa_base.py - Utilidades cartográficas comunes para los mapas temáticos.

Dibuja un raster categórico sobre un mapa estilo atlas de Colombia:
  - grilla de coordenadas con etiquetas en grados (N / O),
  - flecha de norte,
  - límites departamentales con sus nombres,
  - inset del archipiélago de San Andrés y Providencia, con recuadro-X que marca
    su ubicación real en el mapa principal.

No cambia los colores del raster: recibe el colormap y las clases ya definidas
por cada script (Köppen, Givoni, zonificación).
"""

import config

import numpy as np
import geopandas as gpd
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import rioxarray
from mpl_toolkits.axes_grid1.inset_locator import inset_axes

# Departamentos cuyo nombre NO se rotula en el mapa principal (quedan en inset
# o el centroide cae en el mar).
_SIN_ETIQUETA_PRINCIPAL = {"ARCHIPIÉLAGO DE SAN ANDRÉS, PROVIDENCIA Y SANTA CATALINA"}

# Nombre corto para rótulos (abreviar los muy largos).
_NOMBRE_CORTO = {
    "ARCHIPIÉLAGO DE SAN ANDRÉS, PROVIDENCIA Y SANTA CATALINA": "San Andrés",
    "BOGOTÁ, D.C.": "Bogotá",
    "NORTE DE SANTANDER": "N. de Santander",
    "VALLE DEL CAUCA": "Valle del Cauca",
}


def _cargar_departamentos():
    gdf = gpd.read_file(config.DEPARTAMENTOS_GPKG)
    return gdf.to_crs(config.CRS_SALIDA)


def _dibujar_contornos(ax, con_municipios):
    """Contornos administrativos sobre el mapa: municipios (fino), departamentos
    (medio) y límite nacional (grueso). Devuelve el GeoDataFrame de
    departamentos (para las etiquetas)."""
    dep = _cargar_departamentos()
    if con_municipios:
        muni = gpd.read_file(config.MUNICIPIOS_GPKG, columns=["geometry"])
        muni = muni.to_crs(config.CRS_SALIDA)
        muni.boundary.plot(ax=ax, color="0.55", linewidth=0.15)
    dep.boundary.plot(ax=ax, color="0.35", linewidth=0.4)
    pais = gpd.read_file(config.LIMITE_COLOMBIA).to_crs(config.CRS_SALIDA)
    pais.boundary.plot(ax=ax, color="black", linewidth=0.9)
    return dep


def _formato_grados(valor, eje):
    """Etiqueta en grados-minutos: 80°00' O / 4°00' N."""
    grados = int(abs(valor))
    minutos = int(round((abs(valor) - grados) * 60))
    if minutos == 60:
        grados += 1
        minutos = 0
    if eje == "x":
        hemi = "O" if valor < 0 else "E"
    else:
        hemi = "S" if valor < 0 else "N"
    return f"{grados}°{minutos:02d}' {hemi}"


def _clip_path_pais():
    """Construye el Path de matplotlib del polígono de Colombia, para recortar
    visualmente el raster al borde exacto del país (los cuadrados de celda se
    cortan limpios en el límite en vez de sobresalir como dientes)."""
    from matplotlib.path import Path
    gdf = gpd.read_file(config.LIMITE_COLOMBIA).to_crs(config.CRS_SALIDA)
    verts, codes = [], []
    for geom in gdf.geometry:
        polys = geom.geoms if geom.geom_type == "MultiPolygon" else [geom]
        for poly in polys:
            coords = np.asarray(poly.exterior.coords)
            verts.append(coords)
            codes.append([Path.MOVETO]
                         + [Path.LINETO] * (len(coords) - 2)
                         + [Path.CLOSEPOLY])
    return Path(np.vstack(verts), np.hstack(codes))


def _dibujar_raster(ax, codigo, plantilla, cmap, norm, clip_path=None):
    """imshow del raster usando su extensión geográfica real.

    clip_path: Path de matplotlib (coordenadas geográficas) para recortar el
    raster al polígono del país. None = sin recorte.
    """
    from matplotlib.patches import PathPatch
    x = plantilla.x.values
    y = plantilla.y.values
    extent = [x.min(), x.max(), y.min(), y.max()]
    img = np.where(codigo > 0, codigo, np.nan).astype(float)
    im = ax.imshow(img, cmap=cmap, norm=norm, extent=extent, origin="upper",
                   interpolation="nearest")
    if clip_path is not None:
        im.set_clip_path(PathPatch(clip_path, transform=ax.transData))
    return extent


def _flecha_norte(ax):
    """Rosa de los vientos estilo brújula ('N' arriba) en la esquina sup. der.

    Dibuja un triángulo relleno con una muesca en la base (como el símbolo de
    norte clásico), en coordenadas de la figura (fracción del eje)."""
    cx, base, top = 0.945, 0.84, 0.94   # centro x, y de base y de punta
    ancho = 0.018
    # triángulo con muesca: punta arriba, dos lados a la base, muesca central.
    verts = [
        (cx, top),              # punta
        (cx - ancho, base),     # esquina izquierda de la base
        (cx, base + 0.022),     # muesca central (sube un poco)
        (cx + ancho, base),     # esquina derecha de la base
    ]
    ax.add_patch(plt.Polygon(verts, closed=True, facecolor="black",
                             edgecolor="black", lw=0.8,
                             transform=ax.transAxes, zorder=10, clip_on=False))
    ax.text(cx, top + 0.018, "N", transform=ax.transAxes, ha="center",
            va="bottom", fontsize=13, fontweight="bold", zorder=10,
            clip_on=False)


def _etiquetas_departamentos(ax, dep, extent):
    """Rotula cada departamento en su centroide (dentro del extent principal)."""
    proj = dep.to_crs(3116)
    cent = proj.geometry.centroid.to_crs(config.CRS_SALIDA)
    for nombre, pt in zip(dep["dpto_cnmbr"], cent):
        if nombre in _SIN_ETIQUETA_PRINCIPAL:
            continue
        if not (extent[0] <= pt.x <= extent[1] and extent[2] <= pt.y <= extent[3]):
            continue
        txt = _NOMBRE_CORTO.get(nombre, nombre.title())
        ax.text(pt.x, pt.y, txt, fontsize=5.0, ha="center", va="center",
                color="black")


def _inset_san_andres(fig, ax, codigo, plantilla, cmap, norm, clip_path=None):
    """Recuadro ampliado de San Andrés arriba-izquierda + recuadro-X ubicador."""
    from matplotlib.patches import PathPatch
    bx = config.ISLAS_BBOX  # [min_lon, min_lat, max_lon, max_lat]

    # recuadro-X que marca la ubicación real en el mapa principal
    ax.add_patch(plt.Rectangle((bx[0], bx[1]), bx[2] - bx[0], bx[3] - bx[1],
                               fill=False, edgecolor="black", lw=1.6))
    ax.plot([bx[0], bx[2]], [bx[1], bx[3]], color="black", lw=1.2)
    ax.plot([bx[0], bx[2]], [bx[3], bx[1]], color="black", lw=1.2)

    # inset con el raster recortado al bbox de islas
    axins = inset_axes(ax, width="22%", height="22%", loc="upper left",
                       borderpad=0.6)
    x = plantilla.x.values
    y = plantilla.y.values
    mx = (x >= bx[0]) & (x <= bx[2])
    my = (y >= bx[1]) & (y <= bx[3])
    sub = codigo[np.ix_(my, mx)]
    img = np.where(sub > 0, sub, np.nan).astype(float)
    extent_i = [x[mx].min(), x[mx].max(), y[my].min(), y[my].max()]
    im_i = axins.imshow(img, cmap=cmap, norm=norm, extent=extent_i,
                        origin="upper", interpolation="nearest")
    if clip_path is not None:
        im_i.set_clip_path(PathPatch(clip_path, transform=axins.transData))
    axins.set_title("San Andrés y\nProvidencia", fontsize=6)
    axins.set_xticks([]); axins.set_yticks([])
    for s in axins.spines.values():
        s.set_linewidth(1.6)


def dibujar_mapa(codigo, plantilla, cmap, norm, titulo, leyenda_items,
                 ruta_png, con_inset=True, con_recorte=True,
                 con_municipios=True):
    """Dibuja el mapa cartográfico completo y lo guarda.

    codigo         : array (ny, nx) de códigos enteros (0 = sin dato).
    plantilla      : DataArray rioxarray (para coords x/y).
    cmap, norm     : colormap y norma ya construidos por el script (colores fijos).
    titulo         : título del mapa.
    leyenda_items  : lista de (color_hex, etiqueta) para la leyenda.
    ruta_png       : ruta de salida.
    con_inset      : incluir el inset de San Andrés.
    con_recorte    : recortar el raster al polígono exacto del país (elimina los
                     "dientes" de celda que sobresalen del límite). Es solo
                     visual: no modifica los rásters en disco.
    con_municipios : dibujar los contornos municipales (línea fina) además de
                     los departamentales y el nacional.
    """
    clip_path = _clip_path_pais() if con_recorte else None

    fig, ax = plt.subplots(figsize=(10, 11))
    extent = _dibujar_raster(ax, codigo, plantilla, cmap, norm, clip_path)

    # contornos: municipios (fino) + departamentos (medio) + país (grueso)
    dep = _dibujar_contornos(ax, con_municipios)

    # Centrar en Colombia: fijar límites al extent del raster con un margen
    # simétrico (ignora San Andrés, que está lejos al NO y descentra el mapa).
    margen = 0.3
    ax.set_xlim(extent[0] - margen, extent[1] + margen)
    ax.set_ylim(extent[2] - margen, extent[3] + margen)
    ax.set_aspect("equal")

    # grilla de coordenadas
    xt = np.arange(np.ceil(extent[0]), np.floor(extent[1]) + 1, 5)
    yt = np.arange(np.ceil(extent[2]), np.floor(extent[3]) + 1, 5)
    ax.set_xticks(xt); ax.set_yticks(yt)
    ax.set_xticklabels([_formato_grados(v, "x") for v in xt], fontsize=7)
    ax.set_yticklabels([_formato_grados(v, "y") for v in yt], fontsize=7)
    ax.set_xlabel(""); ax.set_ylabel("")   # sin títulos "Geodetic ..."
    ax.grid(True, color="0.6", linewidth=0.4, linestyle="-", alpha=0.6)
    ax.tick_params(length=2)

    _etiquetas_departamentos(ax, dep, extent)
    _flecha_norte(ax)
    if con_inset:
        _inset_san_andres(fig, ax, codigo, plantilla, cmap, norm, clip_path)

    ax.set_title(titulo, fontsize=12)

    # leyenda a la derecha (2 columnas si hay muchas clases)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c, _ in leyenda_items]
    labels = [lab for _, lab in leyenda_items]
    ax.legend(handles, labels, loc="center left", bbox_to_anchor=(1.02, 0.5),
              fontsize=7, frameon=False,
              ncol=1 if len(labels) <= 22 else 2)

    fig.savefig(ruta_png, dpi=140, bbox_inches="tight")
    plt.close(fig)
