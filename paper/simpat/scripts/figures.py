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
    """네 모양에서 크기에 따른 시간. 멈춘 방법은 처음 멈춘 크기에, 한도의 선 위에 빈 표식을 단다."""
    data, old = json.load(open(os.path.join(RES, "e3_counters.json"))), json.load(open(os.path.join(RES, "e3_scale.json")))
    fig, axes = plt.subplots(2, 2, figsize=(6.6, 4.9), sharey=True)
    series = (("family", "definition table (this work)", BLUE, "o", "-"), ("ganak", "Ganak", ORANGE, "s", "--"),
              ("bdd", "BDD, automatic order", AQUA, "^", "-."), ("bdd_order", "BDD, order by place", AQUA, "D", ":"))
    limit = data["limit_s"]
    for ax, shape, xlabel in zip(axes.flat, ("pool", "chain", "twin", "wide"),
                                 ("largest replica count n", "depth d", "depth d ($2^d$ places)", "independent specializations k")):
        rows = [r for r in data["rows"] if r["shape"] == shape]
        for k, (m, label, color, marker, style) in enumerate(series):
            done = [(r["size"], r[m]["prepare"] + r[m]["count"]) for r in rows if isinstance(r[m], dict) and "count" in r[m]]
            ax.plot([x for x, _ in done], [t for _, t in done], color=color, marker=marker, markersize=4, linewidth=1.6,
                    linestyle=style, label=label)
            stop = [r["size"] for r in rows if isinstance(r[m], dict) and "stopped" in r[m]]
            if stop:
                top = limit * 1.7 ** (k + 1)             # 같은 크기에서 멈춘 방법들이 겹치지 않게 한도의 선 위에 층을 둔다
                ax.plot([done[-1][0], stop[0]], [done[-1][1], top], color=color, linewidth=0.8, linestyle=style)
                ax.plot(stop[:1], [top], color=color, marker=marker, markersize=5, markerfacecolor="white", linestyle="none")
        en = [(r["size"], r["enumeration"]["seconds"]) for r in old["rows"] if r["shape"] == shape
              and isinstance(r["enumeration"], dict) and "seconds" in r["enumeration"]]
        if en:
            ax.plot([x for x, _ in en], [t for _, t in en], color=MUTED, marker="v", markersize=4, linewidth=1.6,
                    label="unfold and enumerate")
        ax.axhline(limit, color=MUTED, linewidth=0.6)
        ax.set_yscale("log")
        if shape in ("pool", "chain"):
            ax.set_xscale("log")
        ax.set_xlabel(xlabel)
        ax.set_title(shape, color=INK, fontsize=8, loc="left")
    for ax in axes[:, 0]:
        ax.set_ylabel("time (s)")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, fontsize=7)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(os.path.join(FIG, "e3_scale.pdf"))
    plt.close(fig)


def tandem_figure() -> None:
    """E6: 설계마다 정답과, 종류마다의 모의 결과의 상대 오차."""
    rows = json.load(open(os.path.join(RES, "e6_stochastic.json")))["tandem"]["rows"]
    fig, axes = plt.subplots(1, 3, figsize=(6.6, 2.3), sharey=True)
    for ax, level, title, color, marker in zip(axes, "DSP", ("detailed (queue and servers)", "pooled server", "fixed delay"),
                                               (BLUE, ORANGE, AQUA), "os^"):
        x = [r["exact"] for r in rows]
        y = [100 * (r[level][0] / r["exact"] - 1) for r in rows]
        e = [100 * r[level][1] / r["exact"] for r in rows]
        ax.axhline(0, color=MUTED, linewidth=0.8)
        ax.errorbar(x, y, yerr=e, color=color, marker=marker, markersize=3, linestyle="none", elinewidth=0.7)
        ax.set_title(title, color=INK, fontsize=8, loc="left")
        ax.set_xlabel("exact mean sojourn time")
    axes[0].set_ylabel("deviation of the run (%)")
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "e6_tandem.pdf"))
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
    tandem_figure()


if __name__ == "__main__":
    main()
