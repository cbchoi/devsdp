"""논문 초안의 수가 실험 결과 파일에서 온 것인지 본다.

paper/simpat/numbers.tex 는 scripts/make_numbers.py 가 results/ 의 파일에서 만든다. 결과 파일을 바꾸고
numbers.tex 를 다시 만들지 않았거나, 본문이 없는 매크로를 쓰면 여기서 걸린다.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..", "paper", "simpat")


def test_numbers_tex_is_generated_from_the_result_files():
    out = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "make_numbers.py"), "--check"],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr


def test_every_number_macro_in_the_text_is_defined():
    text = open(os.path.join(ROOT, "main.tex")).read()
    defined = set(re.findall(r"\\newcommand\{\\(\w+)\}", open(os.path.join(ROOT, "numbers.tex")).read()))
    used = set(re.findall(r"\\(E(?:one|two|three|four|five|six)\w+)", text))
    assert used, "본문이 결과 매크로를 하나도 쓰지 않는다"
    assert used <= defined, sorted(used - defined)


def test_no_number_in_the_experiment_section_bypasses_the_macros():
    # 실험 절의 결과 문단에 쉼표로 묶은 큰 수(예: 12,345)가 그대로 적히면 결과 파일과 어긋날 수 있다.
    text = open(os.path.join(ROOT, "main.tex")).read()
    body = text[text.index("\\section{Experiments}"):text.index("\\section{Related work}")]
    assert not re.findall(r"\b\d{1,3},\d{3}\b", body)
