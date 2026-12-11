"""Dibuja el diagrama de Givoni MODIFICADO (hoja 'Givoni Mod') como polígonos.
Ejes según la orientación pedida: HR en X, temperatura en Y.
Script de visualización puntual, no es parte del pipeline."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
import config

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon
import numpy as np
import pandas as pd

PALETA = [
    "#081d58", "#253494", "#225ea8", "#1d91c0", "#41b6c4", "#7fcdbb",
    "#c7e9b4", "#edf8b1", "#ffffcc", "#2ca25f", "#fee391", "#99d8c9",
    "#fe9929", "#d95f0e", "#e31a1c", "#6a51a3",
]

df = pd.read_excel(config.GIVONI_XLSX, sheet_name=config.GIVONI_MOD_HOJA,
                   header=0)
df = df.rename(columns={"Zona": "zona", "Estrategia": "estrategia",
                        "Temp. seca (°C)": "t", "Humedad relativa (%)": "hr"})
df["zona"] = df["zona"].ffill()
df["estrategia"] = df["estrategia"].ffill()
df = df.dropna(subset=["t", "hr"])

fig, ax = plt.subplots(figsize=(11, 10))
for i, (cod_txt, g) in enumerate(df.groupby("zona", sort=False)):
    t = g["t"].astype(float).to_numpy()
    hr = g["hr"].astype(float).to_numpy()
    # EJES ROTADOS: X = humedad relativa, Y = temperatura
    verts = list(zip(hr, t))
    color = PALETA[i % len(PALETA)]
    ax.add_patch(Polygon(verts, closed=True, facecolor=color,
                         edgecolor="black", alpha=0.6, lw=0.9))
    ax.plot(hr, t, "k.", ms=3)
    ax.text(hr.mean(), t.mean(), str(cod_txt), ha="center", va="center",
            fontsize=8, fontweight="bold")

ax.set_xlim(0, 100)     # HR
ax.set_ylim(0, 55)      # Temperatura
ax.set_xlabel("Humedad relativa (%)")
ax.set_ylabel("Temperatura del aire (°C)")
ax.set_title("Diagrama de Givoni modificado (ejes: HR en X, T en Y)")
ax.grid(alpha=0.3)

destino = config.OUTPUTS / "diagrama_givoni_mod.png"
fig.savefig(destino, dpi=130, bbox_inches="tight")
print("Guardado:", destino)
