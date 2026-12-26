"""결과 파일에서 논문의 수를 LaTeX 매크로로 만든다(numbers.tex). 논문의 수는 모두 이 매크로로 쓴다.

쓰는 법: python paper/simulation/scripts/make_numbers.py          numbers.tex 를 다시 쓴다
        python paper/simulation/scripts/make_numbers.py --check  지금의 numbers.tex 가 결과 파일과 같은지만 본다
tests/test_paper_numbers.py 가 --check 와 같은 일을 한다.
"""

from __future__ import annotations

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(HERE, "results")
TARGET = os.path.join(HERE, "numbers.tex")


def thousands(n) -> str:
    return f"{int(n):,}".replace(",", "{,}")


def load(name):
    path = os.path.join(RES, name)
    return json.load(open(path)) if os.path.exists(path) else None


def quantile(n: int, p: float, q: float) -> int:
    """이항분포 Bin(n, p) 의 q 분위수. P(X <= k) 가 q 이상인 가장 작은 k."""
    total = 0.0
    for k in range(n + 1):
        total += math.comb(n, k) * p ** k * (1 - p) ** (n - k)
        if total >= q:
            return k
    return n


def tail(n: int, p: float, k: int) -> float:
    """이항분포 Bin(n, p) 에서 P(X >= k)."""
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def seconds(x: float) -> str:
    return f"{x:.3f}" if x < 0.1 else f"{x:.2f}" if x < 10 else f"{x:.0f}"


def faster(a, b):
    """자동 순서의 BDD 를 만드는 두 방법 가운데 빠른 쪽. 둘 다 끝내지 못했으면 먼저 멈춘 것을 말하는 쪽을 낸다."""
    done = [c for c in (a, b) if isinstance(c, dict) and "count" in c]
    if done:
        return min(done, key=lambda c: c["prepare"] + c["count"])
    return next((c for c in (a, b) if isinstance(c, dict)), a)


def own_exact(design: list, level: str, load: float, lam: float = 1.0) -> float:
    """E6 의 접은 종류가 자기 모델로서 가지는 평균 체류 시간. 식을 여기에 따로 적는다. 모의에 쓴 코드(line.py)를 부르지 않는다.

    S: 평균 처리 시간이 tau/c 인 M/M/1 뒤에 고정 지연 tau(c-1)/c. 지수 서버의 출력은 푸아송이고 고정 지연은 그것을 옮길 뿐이다.
    P: 평균 처리 시간에 Sakasegawa 의 평균 대기 시간을 더한 상수. 지수 분포라 변동계수의 제곱은 1이다.
    """
    total = 0.0
    for (c, kind), work in zip(design, (1.0, 1.5, 0.75)):
        tau = load * work / {"slow": 1.0, "fast": 2.0}[kind]
        rho = lam * tau / c
        if level == "S":
            total += tau / c / (1.0 - rho) + tau * (c - 1) / c
        else:
            total += tau + tau / c * rho ** (math.sqrt(2.0 * (c + 1)) - 1.0) / (1.0 - rho)
    return total


def macros() -> dict:
    out = {}
    b = load("e1_bounded.json")
    t = b["total"]
    out.update({
        "EoneProducts": thousands(sum(b["products"].values())),
        "EoneGenerated": thousands(sum(b["sizes"].values())),
        "EoneSameMeaning": thousands(t["documents"] - b["different_when_respelled"]),
        "EoneDocs": thousands(t["documents"]),
        "EoneRejected": thousands(t["rejected_by_rule"]),
        "EoneVariants": thousands(t["variants"]),
        "EoneWf": thousands(t["wf_variants"]),
        "EoneIll": thousands(t["ill_variants"]),
        "EoneNodes": thousands(t["tree_nodes"]),
        "EoneClusters": thousands(t["clusters"]),
        "EoneAmb": thousands(t["clusters_amb"]),
        "EoneHidden": thousands(t["clusters_hidden"]),
        "EoneRedefDocs": thousands(t["docs_with_redefines"]),
        "EoneClassicDocs": thousands(t["classic_docs"]),
        "EoneClassicModels": thousands(t["classic_models"]),
        "EoneFailures": thousands(b["failures"]),
        "EoneFamilies": str(len(b["sizes"])),
        "EoneMaxVariants": thousands(t["max_variants"]),
        "EoneRejWeight": thousands(t["rejected_W8"]),
        "EoneRejWsix": thousands(t["rejected_W6'"]),
        "EoneRejFiveR": thousands(t["rejected_5-R"]),
        "EoneRejRedef": thousands(t["rejected_redefines"]),
        "EoneRejSeveral": thousands(t["rejected_by_several"]),
    })
    c = load("e1_counter.json")
    if c:
        t = c["total"]
        out["EonecDocs"], out["EonecDiffers"] = thousands(t["documents"]), thousands(c["differs"])
        out["EonecBrokenDocs"] = thousands(t["broken_documents"])
        for k, name in (("no_hiding", "NoHiding"), ("no_rules", "NoRules"), ("no_void", "NoVoid"),
                        ("names_ignored", "NamesIgnored")):
            out[f"Eonec{name}"] = thousands(t[k])
    e3 = load("e3_scale.json")
    if e3:
        out["EthreeLimit"] = f"{e3['limit_s']:.0f}"
        out["EthreeRuns"] = thousands(e3["runs"])
        for shape, key in (("pool", "Pool"), ("chain", "Chain")):
            rows = [r for r in e3["rows"] if r["shape"] == shape]
            big = rows[-1]
            out[f"Ethree{key}Max"] = thousands(big["size"])
            out[f"Ethree{key}MaxDigits"] = thousands(big["family"]["digits"])
            out[f"Ethree{key}MaxSeconds"] = f"{big['family']['seconds']:.2f}"
            out[f"Ethree{key}MaxSecondsLow"] = f"{big['family']['seconds_min']:.2f}"
            out[f"Ethree{key}MaxSecondsHigh"] = f"{big['family']['seconds_max']:.2f}"
            out[f"Ethree{key}MaxMB"] = f"{big['family']['peak_mb']:.1f}"
            done = [r for r in rows if isinstance(r["enumeration"], dict) and "seconds" in r["enumeration"]]
            cut = [r for r in rows if isinstance(r["enumeration"], dict) and "stopped" in r["enumeration"]]
            out[f"Ethree{key}EnumLast"] = thousands(done[-1]["size"])
            out[f"Ethree{key}EnumLastSeconds"] = f"{done[-1]['enumeration']['seconds']:.1f}"
            out[f"Ethree{key}EnumLastVariants"] = thousands(done[-1]["enumeration"]["variants"])
            out[f"Ethree{key}EnumCut"] = thousands(cut[0]["size"]) if cut else "none"
            out[f"Ethree{key}EnumCutWhy"] = cut[0]["enumeration"]["stopped"] if cut else "none"
            if cut and "structural" in cut[0]["enumeration"]:
                out[f"Ethree{key}EnumCutStructural"] = thousands(cut[0]["enumeration"]["structural"])
                out[f"Ethree{key}EnumCutVariants"] = thousands(cut[0]["family"]["variants"])
            out[f"Ethree{key}EnumLastStructural"] = thousands(done[-1]["enumeration"]["structural"])
            out[f"Ethree{key}FamAtEnumLast"] = f"{done[-1]['family']['seconds']:.3f}"
    mu = load("e1_mutants.json")
    if mu:
        first, last = (r["results"] for r in mu["runs"])
        left = [k for k, r in last.items() if r[0] != "caught"]
        assert left == mu["equivalent"]                          # 남은 것은 돌리기 전에 결과가 같다고 적어 둔 변이뿐이다
        core = {f"ses_core/{f}.py" for f in ("folded", "loader", "unfold", "direct", "local", "diagnose", "decisions")}
        out.update({"EoneMutants": str(len(last)), "EoneMutantsFirst": str(sum(r[0] == "caught" for r in first.values())),
                    "EoneMutantsCaught": str(len(last) - len(left)), "EoneMutantsCore": str(sum(m in core for m in mu["module"].values()))})
    e3c = load("e3_counters.json")
    if e3c:
        names = (("family", "Fam"), ("ganak", "Ganak"), ("bdd", "Bdd"), ("bdd_order", "BddOrder"), ("direct", "Enum"), ("modular", "Mod"))
        spent = lambda c: c["prepare"] + c["count"]                                     # noqa: E731
        rows = [dict(r, bdd=faster(r["bdd"], r["bdd_sched"])) for r in e3c["rows"]]
        for shape in ("pool", "chain", "twin", "wide", "variables", "linked"):
            mine = [r for r in rows if r["shape"] == shape]
            for m, name in names:                    # 한도 안에 끝난 가장 큰 크기, 그때의 시간, 그다음 크기와 거기서 멈춘 까닭
                done = [r for r in mine if isinstance(r[m], dict) and "count" in r[m]]
                key = f"Ethreec{shape.capitalize()}{name}"
                if not done:                         # selected 를 가진 제약이 있는 문서에는 쓸 수 없는 방법
                    assert (shape, m) == ("linked", "modular")
                    continue
                out[key + "Max"] = thousands(done[-1]["size"])
                out[key + "Seconds"] = seconds(spent(done[-1][m]))
                stop = [r for r in mine if isinstance(r[m], dict) and "stopped" in r[m]]
                out[key + "Why"] = stop[0][m]["stopped"] if stop else "none"
                out[key + "Next"] = thousands(stop[0]["size"]) if stop else "none"
            out[f"Ethreec{shape.capitalize()}Largest"] = thousands(mine[-1]["size"])
            last = [r for r in mine if isinstance(r["direct"], dict) and "count" in r["direct"]][-1]
            out[f"Ethreec{shape.capitalize()}EnumVariants"] = thousands(last["direct"]["got"][0])
        for case in ("processing", "wsn", "tandem", "feedback", "onevar"):
            row = next(r for r in rows if r["shape"] == case)
            for m, name in names:
                c = row[m]
                out[f"Ethreec{case.capitalize()}{name}"] = seconds(spent(c)) if "count" in c else c["stopped"]
            got = next(row[m]["got"] for m, _ in names if "got" in row[m])
            out[f"Ethreec{case.capitalize()}Variants"] = thousands(got[0]) if got[0].isdigit() else got[0]
    e6 = load("e6_stochastic.json")
    if e6:
        t, w = e6["tandem"], e6["wsn"]
        rows = t["rows"]
        k = len(rows)
        differ = t["differs_from_recursion"]
        assert e6["ties"]["neither"] == 0 and e6["ties"]["reversed"] == len(differ) and sum(e6["ties"].values()) == k * e6["reps"]
        assert all(c["ties"] and c["level"] == "D" for c in differ)     # 어긋난 실행에는 모두 같은 눈금에 나간 일감이 있다
        out.update({"EsixReps": str(e6["reps"]), "EsixJobs": thousands(t["jobs"]), "EsixWarm": thousands(t["warmup"]),
                    "EsixLoad": str(t["load"]), "EsixDesigns": str(k), "EsixRuns": thousands(t["runs"]),
                    "EsixDiffers": str(len(differ)), "EsixSame": thousands(t["runs"] - len(differ)), "EsixTies": str(sum(v for c, v in e6["ties"].items() if c != "none")), "EsixTiesFree": str(e6["ties"]["no_effect"]),
                    "EsixTiesSame": str(e6["ties"]["as_recursion"]), "EsixTiesOther": str(e6["ties"]["reversed"]),
                    "EsixDifferMax": f"{max(100 * abs(c['mean'] - c['mean_recursion']) / c['mean'] for c in differ):.4f}",
                    "EsixVariants": thousands(t["variants"][0]),
                    "EsixLimit": str(quantile(k, 0.05, 0.99)), "EsixEvents": thousands(sum(t["events"].values())),
                    "EsixWsnRuns": thousands(w["runs"]), "EsixWsnEvents": str(w["events"]),
                    "EsixWsnFewest": thousands(min(r["sensors"] for r in w["rows"])), "EsixWsnMost": thousands(max(r["sensors"] for r in w["rows"])),
                    "EsixWsnVariants": thousands(w["variants"][0]), "EsixWsnPoints": str(len(w["rows"]))})
        own = {"D": [r["exact"] for r in rows], "S": [own_exact(r["design"], "S", t["load"]) for r in rows],
               "P": [own_exact(r["design"], "P", t["load"]) for r in rows]}           # 종류마다 자기 모델의 정답
        for level in ("D", "S", "P"):
            gap = [(x - r["exact"]) / r["exact"] for x, r in zip(own[level], rows)]         # 접은 종류의 어긋남. 모의가 아니라 정답끼리
            off = [abs(r[level][0] - x) / x for x, r in zip(own[level], rows)]              # 모의와 자기 정답의 차이
            pick = min(range(k), key=lambda i: rows[i][level][0])
            out[f"Esix{level}GapMean"] = f"{100 * sum(map(abs, gap)) / k:.1f}"
            out[f"Esix{level}GapMax"] = f"{100 * max(map(abs, gap)):.1f}"
            out[f"Esix{level}OffMean"] = f"{100 * sum(off) / k:.1f}"
            out[f"Esix{level}OffMax"] = f"{100 * max(off):.1f}"
            out[f"Esix{level}Rank"] = str(1 + sum(r["exact"] < rows[pick]["exact"] for r in rows))
            if level != "P":                             # 지연은 모든 일감이 같은 시간을 머물러 구간의 폭이 0이다
                out[f"Esix{level}Miss"] = str(sum(abs(r[level][0] - x) > r[level][1] for x, r in zip(own[level], rows)))
                out[f"Esix{level}MissLow"] = str(sum(r[level][0] < x - r[level][1] for x, r in zip(own[level], rows)))
                out[f"Esix{level}MissProb"] = f"{tail(k, 0.05, int(out[f'Esix{level}Miss'])):.2f}"
                signed = [100 * (r[level][0] - x) / x for x, r in zip(own[level], rows)]        # 부호를 살린 차이. 설계마다 난수가 달라 서로 독립이다
                bias = sum(signed) / k
                out[f"Esix{level}Bias"] = f"{bias:.2f}"
                out[f"Esix{level}BiasWidth"] = f"{1.96 * math.sqrt(sum((v - bias) ** 2 for v in signed) / (k - 1) / k):.2f}"
                out[f"Esix{level}WidthMean"] = f"{100 * sum(r[level][1] / x for x, r in zip(own[level], rows)) / k:.1f}"
                out[f"Esix{level}WidthMax"] = f"{100 * max(r[level][1] / x for x, r in zip(own[level], rows)):.1f}"
        assert max(abs(r["P"][0] - x) / x for x, r in zip(own["P"], rows)) < 1e-6
        out["EsixMissBoth"] = str(sum(all(abs(r[v][0] - own[v][i]) > r[v][1] for v in "DS") for i, r in enumerate(rows)))
        out["EsixUtilMax"] = f"{max(r['utilisation'] for r in rows):.2f}"
        inner = [r for r in w["rows"] if 0.0 < r["exact"] < 1.0]
        edge = [r for r in w["rows"] if not 0.0 < r["exact"] < 1.0]
        missed = sum(abs(r["sim"][0] - r["exact"]) > r["sim"][1] for r in inner)
        out.update({"EsixWsnInner": str(len(inner)), "EsixWsnLimit": str(quantile(len(inner), 0.05, 0.99)),
                    "EsixWsnMiss": str(missed), "EsixWsnMissProb": f"{tail(len(inner), 0.05, missed):.2f}",
                    "EsixWsnEdge": str(len(edge)), "EsixWsnEdgeEqual": str(sum(r["sim"][0] == r["exact"] for r in edge)),
                    "EsixWsnMaxErr": f"{max(abs(r['sim'][0] - r['exact']) for r in inner):.3f}"})
    e4 = load("e4_runs.json")
    e4e = load("e4_effort.json")
    base = load("e4_baseline.json")
    if e4 and e4e and base:
        out["EfourVariants"] = str(e4["variants"])
        for case, name in (("processing", "Efour"), ("tandem", "Esix")):
            out[name + "Selections"] = thousands(e4e["selections"][case]["selections"])
        assert str(e4e["selections"]["processing"]["variants"]) == out["EfourVariants"]
        assert thousands(e4e["selections"]["tandem"]["variants"]) == out["EsixVariants"]
        out["EfourRuns"] = str(len(e4["runs"]))
        out["EfourHorizon"] = f"{e4['horizon']:.0f}"
        oo, flat, pv = e4e["OO"], e4e["no_inheritance"], e4e["per_variant"]
        for k, name in (("total", "Decl"), ("ports", "Ports"), ("yaml_lines", "Lines"),
                        ("duplicated_lines", "Dup"), ("couplings", "Coup"), ("definitions", "Defs"),
                        ("specializations", "Specs"), ("attributes", "Attrs"), ("decompositions", "Decs"), ("parts", "Parts")):
            out[f"Efour{name}OO"] = str(oo[k])
            out[f"Efour{name}Flat"] = str(flat[k])
            out[f"Efour{name}Classic"] = str(base["classic"][k])
        for c, name in ((oo, "OO"), (flat, "Flat"), (base["classic"], "Classic")):      # 정의까지 세면
            out["EfourSum" + name] = str(c["total"] + c["definitions"])
        out["EfourChangeAddOO"] = str(base["change"]["OO"]["lines_added"])
        out["EfourChangeAddClassic"] = str(base["change"]["classic"]["lines_added"])
        tool = base["tool_format"]
        out["EfourToolLinesClassic"] = str(tool["classic_yaml_lines"])
        out["EfourToolChangeAddClassic"] = str(tool["classic_change"]["lines_added"])
        out["EfourPerVariantNodes"] = thousands(pv["tree_nodes"])
        out["EfourPerVariantEntities"] = thousands(pv["entity_nodes"])
        agg = {(r["num_servers"], r["service_time"]): r["completed"] for r in e4["runs"]
               if r["pool"] == "Aggregated" and r["policy"] == "fifo"}
        rep = {(r["num_servers"], r["service_time"]): r["completed"] for r in e4["runs"]
               if r["pool"] == "Replicated" and r["policy"] == "fifo"}
        assert all(r["completed"] == same["completed"] for r in e4["runs"] for same in e4["runs"]        # 정책은 처리량을 바꾸지 않는다
                   if (r["num_servers"], r["service_time"], r["pool"]) == (same["num_servers"], same["service_time"], same["pool"]))
        out["EfourCombos"] = str(len(rep))
        out["EfourOverloaded"] = str(sum(c < s for c, s in rep))                # 도착이 단위 시간에 하나이므로 서버가 처리 시간보다 적으면 넘친다
        out["EfourAggThreeFour"] = str(agg[(3, 4.0)])
        out["EfourRepThreeFour"] = str(rep[(3, 4.0)])
        out["EfourAggTwoThree"] = str(agg[(2, 3.0)])
        out["EfourRepTwoThree"] = str(rep[(2, 3.0)])
    e5 = load("e5_readings.json")
    if e5:
        s = e5["summary"]
        for g, key in (("random", "Rand"), ("random_ruled", "Ruled")):
            out[f"Efive{key}Docs"] = str(s[f"{g}|docs"])
            out[f"Efive{key}CFVariants"] = thousands(s[f"{g}|CF|variants"])
            out[f"Efive{key}AVariants"] = thousands(s[f"{g}|A|variants"])
            out[f"Efive{key}CFOpen"] = str(s[f"{g}|CF|open_points"])
            out[f"Efive{key}AOpen"] = str(s[f"{g}|A|open_points"])
            out[f"Efive{key}CFMore"] = str(s[f"{g}|CF_more_variants"])
            out[f"Efive{key}AMore"] = str(s[f"{g}|A_more_variants"])
            out[f"Efive{key}CFStuck"] = str(s.get(f"{g}|CF|docs_with_stuck", 0))
            out[f"Efive{key}AStuck"] = str(s.get(f"{g}|A|docs_with_stuck", 0))
            out[f"Efive{key}OVariants"] = thousands(s[f"{g}|O|variants"])
            out[f"Efive{key}OOpen"] = str(s[f"{g}|O|open_points"])
            out[f"Efive{key}OStuck"] = str(s[f"{g}|O|docs_with_stuck"])
        out["EfiveOpenRatioOwn"], out["EfiveOpenRatioAll"] = (f"{s['random|CF|open_points'] / s[f'random|{k}|open_points']:.1f}" for k in "OA")
        out["EfiveDerived"], out["EfiveInherits"] = str(s["random|derived"]), str(s["random|inherits"])
        out["EfiveStuckBoth"] = str(s["random_ruled|stuck_in_both"])
        out["EfiveStuckOnlyCF"], out["EfiveStuckOnlyA"] = str(s["random_ruled|stuck_only_CF"]), str(s["random_ruled|stuck_only_A"])
        assert s["E4 processing_oo|A|variants"] == s["E4 processing_oo|O|variants"] and s["E4 processing_oo|O|open_points"] == 0
        out["EfiveOldVariants"] = " and ".join(str(s[f"{g}|CF|variants"]) for g in ("processing_system", "sensor_node"))
        assert all(s[f"{g}|CF|variants"] == s[f"{g}|{k}|variants"] for g in ("processing_system", "sensor_node") for k in "AO")
        out["EfiveCaseCF"] = str(s["E4 processing_oo|CF|variants"])
        out["EfiveCaseA"] = str(s["E4 processing_oo|A|variants"])
        out["EfiveCaseAOpen"] = str(s["E4 processing_oo|A|open_points"])
        out["EfiveCaseCFOpen"] = str(s["E4 processing_oo|CF|open_points"])
    e2 = load("e2_import.json")
    if e2:
        rows = e2["rows"]
        verdicts = [r.get("verdict", "") for r in rows]
        out["EtwoExamples"] = str(len(rows))
        out["EtwoFull"] = str(sum(v.startswith("옮김") or v == "full" for v in verdicts))
        out["EtwoPartial"] = str(sum(v.startswith("일부") or v == "partial" for v in verdicts))
        out["EtwoFailed"] = str(sum(v.startswith("못") or v == "failed" for v in verdicts))
        out["EtwoUncountable"] = str(sum(not isinstance(r.get("variants"), int) for r in rows))
        out["EtwoPairs"] = str(sum(r.get("assignments_tried", 0) for r in rows))
    return out


def render(m: dict) -> str:
    lines = ["% 이 파일은 scripts/make_numbers.py 가 결과 파일에서 만든다. 손으로 고치지 않는다."]
    lines += [f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in sorted(m.items())]
    return "\n".join(lines) + "\n"


def main(argv) -> int:
    text = render(macros())
    if argv == ["--check"]:
        same = os.path.exists(TARGET) and open(TARGET).read() == text
        print("같다" if same else "다르다")
        return 0 if same else 1
    open(TARGET, "w").write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
