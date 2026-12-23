"""결과 파일에서 논문의 수를 LaTeX 매크로로 만든다(numbers.tex). 논문의 수는 모두 이 매크로로 쓴다.

쓰는 법: python paper/simpat/scripts/make_numbers.py          numbers.tex 를 다시 쓴다
        python paper/simpat/scripts/make_numbers.py --check  지금의 numbers.tex 가 결과 파일과 같은지만 본다
tests/test_paper_numbers.py 가 --check 와 같은 일을 한다.
"""

from __future__ import annotations

import json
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


def macros() -> dict:
    out = {}
    b = load("e1_bounded.json")
    t = b["total"]
    out.update({
        "EoneGenerated": thousands(sum(b["sizes"].values())),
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
        for shape, key in (("pool", "Pool"), ("chain", "Chain")):
            rows = [r for r in e3["rows"] if r["shape"] == shape]
            big = rows[-1]
            out[f"Ethree{key}Max"] = thousands(big["size"])
            out[f"Ethree{key}MaxDigits"] = thousands(big["family"]["digits"])
            out[f"Ethree{key}MaxSeconds"] = f"{big['family']['seconds']:.2f}"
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
    e4 = load("e4_runs.json")
    e4e = load("e4_effort.json")
    base = load("e4_baseline.json")
    if e4 and e4e and base:
        out["EfourVariants"] = str(e4["variants"])
        out["EfourRuns"] = str(len(e4["runs"]))
        out["EfourHorizon"] = f"{e4['horizon']:.0f}"
        oo, flat, pv = e4e["OO"], e4e["no_inheritance"], e4e["per_variant"]
        for k, name in (("total", "Decl"), ("ports", "Ports"), ("yaml_lines", "Lines"),
                        ("duplicated_lines", "Dup"), ("couplings", "Coup"), ("definitions", "Defs"),
                        ("specializations", "Specs")):
            out[f"Efour{name}OO"] = str(oo[k])
            out[f"Efour{name}Flat"] = str(flat[k])
            out[f"Efour{name}Classic"] = str(base["classic"][k])
        out["EfourChangeAddOO"] = str(base["change"]["OO"]["lines_added"])
        out["EfourChangeAddClassic"] = str(base["change"]["classic"]["lines_added"])
        out["EfourPerVariantNodes"] = thousands(pv["tree_nodes"])
        out["EfourPerVariantEntities"] = thousands(pv["entity_nodes"])
        agg = {(r["num_servers"], r["service_time"]): r["completed"] for r in e4["runs"]
               if r["pool"] == "Aggregated" and r["policy"] == "fifo"}
        rep = {(r["num_servers"], r["service_time"]): r["completed"] for r in e4["runs"]
               if r["pool"] == "Replicated" and r["policy"] == "fifo"}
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
        out["EfiveCaseCF"] = str(s["E4 processing_oo|CF|variants"])
        out["EfiveCaseA"] = str(s["E4 processing_oo|A|variants"])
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
