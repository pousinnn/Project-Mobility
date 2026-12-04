"""
Heatmap de congestión del mapa.

Corre el CityModel sin servidor ni frontend y cuenta, para cada celda, cuántas
veces un carro se quedó ESPERANDO en ella (en un step no se movió: por un
semáforo en rojo o por otro carro adelante). Las celdas con más espera son
donde se congestiona el tráfico.

Uso (desde la carpeta TrafficBackend, donde está city_files/):
    pip install matplotlib numpy        # si no los tienes
    python heatmap_congestion.py                       # 1000 steps, seed 42
    python heatmap_congestion.py --steps 2000 --seed 7 --out mapa.png

Usa el model.py y agent.py tal como estén, así que refleja SPAWN_INTERVAL,
los puntos de salida, etc. que tengas configurados.
"""

import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap, PowerNorm
from matplotlib.lines import Line2D

from traffic_base.agent import Car, Destination, Obstacle
from traffic_base.model import CityModel


def simulate(steps, seed):
    """Corre el modelo y devuelve (modelo, espera, visitas, steps_corridos).

    espera[y, x]:  carros-step que un carro estuvo detenido en la celda
    visitas[y, x]: carros-step que hubo algún carro en la celda (densidad)
    """
    model = CityModel(seed=seed)
    waiting = np.zeros((model.height, model.width))
    visits = np.zeros((model.height, model.width))
    done = 0

    for _ in range(steps):
        if not model.running:
            break
        before = {
            car.unique_id: car.cell.coordinate
            for car in model.agents
            if isinstance(car, Car)
        }
        model.step()
        done += 1
        for car in model.agents:  # solo los carros que siguen en el mapa
            if not isinstance(car, Car):
                continue
            x, y = car.cell.coordinate
            visits[y, x] += 1
            if before.get(car.unique_id) == (x, y):  # no se movió en este step
                waiting[y, x] += 1
    return model, waiting, visits, done


def draw(model, waiting, visits, done, out, top):
    h, w = waiting.shape

    # Capa base: 0 = vacío, 1 = calle, 2 = edificio, 3 = destino
    base = np.zeros((h, w))
    for (x, y) in model.road_dir:
        base[y, x] = 1
    for agent in model.agents:
        if isinstance(agent, Obstacle):
            x, y = agent.cell.coordinate
            base[y, x] = 2
        elif isinstance(agent, Destination):
            x, y = agent.cell.coordinate
            base[y, x] = 3
    base_cmap = ListedColormap(["#14181c", "#2c3238", "#57504a", "#3f6f8f"])

    fig, ax = plt.subplots(figsize=(11, 11.4), dpi=130)
    fig.patch.set_facecolor("#0d1013")
    ax.set_facecolor("#0d1013")
    extent = (-0.5, w - 0.5, -0.5, h - 0.5)
    ax.imshow(base, origin="lower", cmap=base_cmap, vmin=0, vmax=3,
              extent=extent, interpolation="nearest")

    # Capa de calor: solo donde hubo espera (en las demás celdas se ve la calle)
    heat = np.ma.masked_where(waiting == 0, waiting)
    img = ax.imshow(heat, origin="lower", cmap="YlOrRd", extent=extent,
                    interpolation="nearest",
                    norm=PowerNorm(gamma=0.5, vmin=1, vmax=waiting.max()))

    # Semáforos y puntos de salida
    lights = [light.cell.coordinate for light in model.traffic_lights]
    ax.scatter([c[0] for c in lights], [c[1] for c in lights], marker="s", s=34,
               facecolors="none", edgecolors="#9be37f", linewidths=1.2, zorder=3)
    spawns = [cell.coordinate for cell in model.spawn_cells]
    ax.scatter([c[0] for c in spawns], [c[1] for c in spawns], marker="^", s=90,
               color="#7fd1ff", edgecolors="white", linewidths=0.8, zorder=4)

    # Las celdas más congestionadas, numeradas
    order = np.argsort(waiting, axis=None)[::-1][:top]
    ranking = []
    for rank, idx in enumerate(order, start=1):
        y, x = divmod(int(idx), w)
        if waiting[y, x] == 0:
            break
        ranking.append((rank, x, y, int(waiting[y, x]), int(visits[y, x])))
        ax.scatter([x], [y], s=330, facecolors="none", edgecolors="white",
                   linewidths=1.6, zorder=5)
        ax.text(x, y, str(rank), ha="center", va="center", color="white",
                fontsize=8, fontweight="bold", zorder=6)

    ax.set_xticks(range(0, w, 5))
    ax.set_yticks(range(0, h, 5))
    ax.tick_params(colors="#8a949e", labelsize=8)
    for spine in ax.spines.values():
        spine.set_color("#2c3238")
    ax.set_xlabel("x (celda)", color="#8a949e")
    ax.set_ylabel("y (celda)", color="#8a949e")

    total_wait = waiting.sum()
    ax.set_title(
        f"Congestión: carros detenidos por celda\n"
        f"{done} steps · {model.cars_added} carros agregados · "
        f"{model.arrived} llegaron a su destino",
        color="white", fontsize=12, pad=12)

    cbar = fig.colorbar(img, ax=ax, fraction=0.04, pad=0.02)
    cbar.set_label("steps que un carro estuvo detenido en la celda",
                   color="#c5ccd3")
    cbar.ax.yaxis.set_tick_params(color="#8a949e")
    plt.setp(cbar.ax.get_yticklabels(), color="#8a949e")

    legend = [
        Line2D([], [], marker="s", ls="", mfc="#2c3238", mec="none", label="calle sin espera"),
        Line2D([], [], marker="s", ls="", mfc="#57504a", mec="none", label="edificio"),
        Line2D([], [], marker="s", ls="", mfc="#3f6f8f", mec="none", label="destino"),
        Line2D([], [], marker="s", ls="", mfc="none", mec="#9be37f", label="semáforo"),
        Line2D([], [], marker="^", ls="", mfc="#7fd1ff", mec="white", label="punto de salida"),
        Line2D([], [], marker="o", ls="", mfc="none", mec="white", ms=9, label="más congestionadas"),
    ]
    ax.legend(handles=legend, loc="upper center", bbox_to_anchor=(0.5, -0.07),
              ncol=6, frameon=False, labelcolor="#c5ccd3", fontsize=8,
              handletextpad=0.3, columnspacing=1.2)

    fig.savefig(out, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)

    print(f"Guardado: {out}")
    print(f"Espera total: {int(total_wait)} carros-step en "
          f"{int((waiting > 0).sum())} celdas")
    print("\n #   (x, y)   steps detenidos   steps con carro")
    for rank, x, y, wait, visit in ranking:
        print(f"{rank:2d}   ({x:2d},{y:2d})   {wait:15d}   {visit:15d}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--steps", type=int, default=1000, help="steps a simular")
    parser.add_argument("--seed", type=int, default=42, help="semilla del modelo")
    parser.add_argument("--top", type=int, default=5, help="celdas a numerar")
    parser.add_argument("--out", default="heatmap_congestion.png")
    args = parser.parse_args()

    model, waiting, visits, done = simulate(args.steps, args.seed)
    draw(model, waiting, visits, done, args.out, args.top)