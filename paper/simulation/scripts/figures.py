"""논문의 그림을 결과 파일에서 그린다. results/*.json 을 읽어 figures/*.pdf 를 쓴다.

쓰는 법: python paper/simulation/scripts/figures.py
"""

from __future__ import annotations

import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from make_numbers import faster, own_exact  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(HERE, "results")
FIG = os.path.join(HERE, "figures")
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED = "#191919", "#666666"

plt.rcParams.update({"font.size": 8, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED,
                     "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.5, "lines.linewidth": 2,
                     "legend.frameon": False, "pdf.fonttype": 42})


def halted(ax, last: tuple, size: float, top: float, color: str, marker: str, style: str) -> None:
    """멈춘 크기의 빈 표식. 같은 크기에서 멈춘 방법들이 겹치지 않게 한도의 선 위에 층(top)을 둔다."""
    ax.plot([last[0], size], [last[1], top], color=color, linewidth=0.8, linestyle=style)
    ax.plot([size], [top], color=color, marker=marker, markersize=5, markerfacecolor="white", linestyle="none")


def scale_figure() -> None:
    """여섯 모양에서 크기에 따른 시간. 멈춘 방법은 처음 멈춘 크기에, 한도의 선 위에 빈 표식을 단다."""
    data = json.load(open(os.path.join(RES, "e3_counters.json")))
    fig, axes = plt.subplots(2, 3, figsize=(6.6, 4.6), sharey=True)
    series = (("family", "our evaluator", BLUE, "o", "-"), ("modular", "Ganak, definition by definition", ORANGE, "P", "-"),
              ("ganak", "Ganak, whole formula", ORANGE, "s", "--"),
              ("bdd", "BDD, automatic order", AQUA, "^", "-."), ("bdd_order", "BDD, order by place", AQUA, "D", ":"),
              ("direct", "enumeration", MUTED, "v", "-"))
    limit = data["limit_s"]
    for ax, shape, xlabel in zip(axes.flat, ("pool", "chain", "twin", "wide", "variables", "linked"),
                                 ("largest replica count n", "depth d", "depth d ($2^d$ places)", "specializations k", "variables m",
                                  "linked specializations k")):
        rows = [dict(r, bdd=faster(r["bdd"], r["bdd_sched"])) for r in data["rows"] if r["shape"] == shape]
        for k, (m, label, color, marker, style) in enumerate(series):
            done = [(r["size"], r[m]["prepare"] + r[m]["count"]) for r in rows if isinstance(r[m], dict) and "count" in r[m]]
            ax.plot([x for x, _ in done], [t for _, t in done], color=color, marker=marker, markersize=4, linewidth=1.6,
                    linestyle=style, label=label)
            stop = [r["size"] for r in rows if isinstance(r[m], dict) and r[m].get("stopped") in ("time", "memory")]
            if stop:
                halted(ax, done[-1], stop[0], limit * 1.6 ** (k + 1), color, marker, style)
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
    """E6: 정밀과 묶음의 모의 결과가 자기 정답에서 벗어난 정도와, 접은 두 종류의 정답이 정밀의 정답에서 벗어난 정도."""
    t = json.load(open(os.path.join(RES, "e6_stochastic.json")))["tandem"]
    rows = t["rows"]
    x = [r["exact"] for r in rows]
    own = {level: [own_exact(r["design"], level, t["load"]) for r in rows] for level in "SP"}
    fig, axes = plt.subplots(1, 3, figsize=(6.6, 2.5), sharey=True)
    for ax, level, truth, title, color, marker in ((axes[0], "D", x, "detailed: run against exact", BLUE, "o"),
                                                   (axes[1], "S", own["S"], "pooled: run against its exact", ORANGE, "s")):
        ax.errorbar(x, [100 * (r[level][0] / v - 1) for r, v in zip(rows, truth)], yerr=[100 * r[level][1] / v for r, v in zip(rows, truth)],
                    color=color, marker=marker, markersize=3, linestyle="none", elinewidth=0.7)
        ax.set_title(title, color=INK, fontsize=8, loc="left")
    for level, name, color, marker in (("S", "pooled", ORANGE, "s"), ("P", "delay", AQUA, "^")):
        axes[2].plot(x, [100 * (v / e - 1) for v, e in zip(own[level], x)], color=color, marker=marker, markersize=3.5,
                     linestyle="none", label=name)
    axes[2].set_title("exact, against detailed", color=INK, fontsize=8, loc="left")
    axes[2].legend(fontsize=7, loc="upper right")
    for ax in axes:
        ax.axhline(0, color=MUTED, linewidth=0.8)
        ax.set_xlabel("exact mean time, detailed")
    axes[0].set_ylabel("deviation (%)")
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
