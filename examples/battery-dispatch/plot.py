"""Render the first day that reaches the recorded weekly peak."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import MultipleLocator

root = Path(__file__).resolve().parent
with (root / "schedule.csv").open(encoding="utf8") as f:
    rows = list(csv.DictReader(f))
day = int(max(rows, key=lambda r: float(r["load_kw"]))["day"])
offset = 96 * (day - 1)
sample = rows[offset:offset + 96]
load = [float(r["load_kw"]) for r in sample]
grid = [float(r["grid_kw"]) for r in sample]
initial = float(sample[0]["stock_kwh"]) - int(sample[0]["step"]) * 0.95
stock = [initial] + [float(r["stock_kwh"]) for r in sample]
hours = [i / 4 for i in range(97)]
ink, teal, amber, slate = "#152c40", "#007970", "#b75117", "#455d76"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": ink})
fig, (ax, soc) = plt.subplots(2, 1, figsize=(11, 6.2), sharex=True,
                              gridspec_kw={"height_ratios": [2, 1]})
fig.subplots_adjust(left=.075, right=.972, top=.75, bottom=.11, hspace=.35)
fig.text(.075, .94, f"DAY {day}    /    SYNTHETIC FACTORY    /    15-MINUTE INTERVALS",
         fontsize=10, color=slate, weight="bold")
fig.text(.075, .865, f"Battery dispatch cuts peak grid demand from {max(load):g} to {max(grid):g} kW",
         fontsize=19, weight="bold")
for panel in (ax, soc):
    panel.set_xlim(0, 24)
    panel.set_axisbelow(True)
    panel.grid(True, color="#dde5eb", lw=.7)
    panel.tick_params(length=0, pad=7, colors=slate, labelsize=10)
    for s in panel.spines.values():
        s.set_visible(False)
ax.set_ylim(0, 90)
ax.yaxis.set_major_locator(MultipleLocator(20))
ax.stairs(load, hours, baseline=None, color=amber, ls=(0, (3, 3)), lw=1.5, zorder=2.5,
          label="Factory load")
ax.stairs(grid, hours, baseline=None, color=teal, lw=2, label="Grid import")
ax.axhline(max(grid), color=teal, lw=1, ls=":", alpha=.85)
ax.legend(loc="lower right", ncol=2, bbox_to_anchor=(1.01, 1.01), frameon=False, borderaxespad=0)
ax.set_title("Power (kW)", loc="left", fontsize=12, weight="bold", pad=9)
t = load.index(max(load))
x = t / 4 + .125
ax.plot([x, x], [grid[t], load[t]], "o-", lw=1.6, ms=5, color=ink)
ax.annotate(f"{sample[t]['time']}   −{load[t]-grid[t]:g} kW", (x, load[t]),
            xytext=(16, 2), textcoords="offset points", fontsize=11, weight="bold",
            va="center", bbox=dict(facecolor="white", edgecolor="none", pad=1))
soc.plot(hours, stock, color=ink, lw=2)
soc.fill_between(hours, stock, color="#d9e8f2")
soc.set_ylim(0, 40)
soc.set_yticks([0, 19, 38])
soc.set_title("Stored energy (kWh)", loc="left", fontsize=12, weight="bold", pad=9)
soc.set_xticks(range(0, 25, 3), [f"{i:02d}:00" for i in range(0, 25, 3)])
fig.savefig(root / "dispatch.png", dpi=160, facecolor="white", metadata={"Software": None})
