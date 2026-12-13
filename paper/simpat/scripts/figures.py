"""논문의 그림을 결과 파일에서 그린다. results/*.json 을 읽어 figures/*.pdf 를 쓴다.

쓰는 법: python paper/simpat/scripts/figures.py
"""

from __future__ import annotations

import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(HERE, "results")
FIG = os.path.join(HERE, "figures")
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED = "#191919", "#666666"

plt.rcParams.update({"font.size": 8, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED,
                     "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.5, "lines.linewidth": 2,
                     "legend.frameon": False, "pdf.fonttype": 42})


def scale_figure() -> None:
    data = json.load(open(os.path.join(RES, "e3_scale.json")))
    fig, axes = plt.subplots(1, 2, figsize=(6.6, 2.6))
    for ax, shape, xlabel in zip(axes, ("pool", "chain"), ("replicas N (Leaf x 1..N)", "depth D")):
        rows = [r for r in data["rows"] if r["shape"] == shape]
        xs = [r["size"] for r in rows]
        ax.plot(xs, [r["family"]["seconds"] for r in rows], color=BLUE, marker="o", markersize=4,
                label="definition table (this work)")
        en = [(r["size"], r["enumeration"]["seconds"]) for r in rows
              if isinstance(r["enumeration"], dict) and "seconds" in r["enumeration"]]
        ax.plot([x for x, _ in en], [t for _, t in en], color=ORANGE, marker="s", markersize=4,
                label="unfold and enumerate")
        cut = [r["size"] for r in rows if isinstance(r["enumeration"], dict) and "stopped" in r["enumeration"]]
        if cut:
            ax.axhline(data["limit_s"], color=MUTED, linewidth=0.8, linestyle=":")
            ax.annotate(f"enumeration stopped (time or memory limit) at size {cut[0]}", (xs[0], data["limit_s"]),
                        xytext=(0, 3), textcoords="offset points", color=MUTED, fontsize=7)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel(xlabel)
        ax.set_ylabel("time (s), median of 3")
        ax.set_title(shape, color=INK, fontsize=8, loc="left")
    axes[0].legend(loc="center right", fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "e3_scale.pdf"))
    plt.close(fig)


def case_figure() -> None:
    data = json.load(open(os.path.join(RES, "e4_runs.json")))
    runs = [r for r in data["runs"] if r["policy"] == "fifo"]
    fig, axes = plt.subplots(1, 4, figsize=(6.6, 2.2), sharey=True)
    for ax, n in zip(axes, (1, 2, 3, 4)):
        for pool, color, marker, style, width in (("Replicated", BLUE, "o", "-", 3.2), ("Aggregated", ORANGE, "s", "--", 1.6),
                                                  ("Dual/dualDec", AQUA, "^", ":", 1.6)):
            pts = sorted((r["service_time"], r["completed"]) for r in runs
                         if r["num_servers"] == n and r["pool"] == pool)
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=color, marker=marker, markersize=4,
                    linestyle=style, linewidth=width,
                    label=pool.replace("Dual/dualDec", "Dual (own decomposition)"))
        ax.set_title(f"num_servers = {n}", color=INK, fontsize=8, loc="left")
        ax.set_xlabel("service time")
        ax.set_xticks([2, 3, 4])
    axes[0].set_ylabel(f"jobs completed by t = {data['horizon']:.0f}")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, fontsize=7)
    fig.tight_layout(rect=(0, 0, 1, 0.88))
    fig.savefig(os.path.join(FIG, "e4_runs.pdf"))
    plt.close(fig)


def main() -> None:
    os.makedirs(FIG, exist_ok=True)
    scale_figure()
    case_figure()


if __name__ == "__main__":
    main()
