"""문헌 도구 SESToPy 를 명령줄 모드로 돌려 결과 파일을 모은다 (22 문서의 A-4, 실험 E2).

이 스크립트는 그 도구를 돌려도 되는 곳(책임자가 정한 CI 작업 등)에서만 돌린다. 이 작업 환경에서는 돌리지 않는다. 그 도구는
GPLv3 이고 이 저장소에 넣지 않는다. 작업이 고정된 커밋을 받아 오고, 이 스크립트가 탐침마다 가지치기와
평탄화를 부른다. 알림 창은 sestopy_shim/sitecustomize.py 가 표준 오류의 한 줄로 바꾼다.

쓰는 법
  python tools/compare/run_sestopy.py SESTOPY_DIR PROBES.json OUT_DIR [--timeout 120]

PROBES.json 은 [{"id": ..., "example": "Examples/Example_07.jsonsestree", "vars": ["VAR1=1", "VAR2=2"]}, ...].
OUT_DIR 에 탐침마다 가지친 파일(pes), 평탄화한 파일(fpes), 출력과 알림을 남기고 summary.json 을 적는다.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time

SHIM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sestopy_shim")


def call(sestopy: str, args: list, timeout: float) -> dict:
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=SHIM)
    started = time.perf_counter()
    try:
        p = subprocess.run([sys.executable, "main.py", *args], cwd=sestopy, env=env, capture_output=True,
                           text=True, timeout=timeout)
        out, err, code, timed_out = p.stdout, p.stderr, p.returncode, False
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
        code, timed_out = None, True
    messages = [line for line in err.splitlines() if line.startswith("[SESTOPY-MESSAGE]")]
    return {"exit": code, "timed_out": timed_out, "seconds": round(time.perf_counter() - started, 3),
            "stdout": out[-4000:], "stderr": err[-4000:], "messages": messages}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sestopy")
    ap.add_argument("probes")
    ap.add_argument("out")
    ap.add_argument("--timeout", type=float, default=120.0)
    a = ap.parse_args()
    sestopy = os.path.abspath(a.sestopy)
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    rows = []
    for probe in json.load(open(a.probes)):
        work = os.path.join(out, probe["id"])
        os.makedirs(work, exist_ok=True)
        ses = os.path.join(work, "ses.jsonsestree")
        shutil.copyfile(os.path.join(sestopy, probe["example"]), ses)
        pes, fpes = os.path.join(work, "pes.jsonsestree"), os.path.join(work, "fpes.jsonsestree")
        prune = call(sestopy, ["-p", ses, "[" + ",".join(probe["vars"]) + "]", "-o", pes], a.timeout)
        prune["output"] = os.path.isfile(pes)
        flat = None
        if prune["output"]:
            flat = call(sestopy, ["-f", pes, "-o", fpes], a.timeout)
            flat["output"] = os.path.isfile(fpes)
        rows.append({"id": probe["id"], "example": probe["example"], "vars": probe["vars"],
                     "prune": prune, "flatten": flat})
        print(probe["id"], "prune", prune["exit"], prune["output"], "flatten",
              None if flat is None else (flat["exit"], flat["output"]), flush=True)
    with open(os.path.join(out, "summary.json"), "w") as f:
        json.dump(rows, f, indent=1, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
