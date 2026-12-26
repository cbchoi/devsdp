#!/bin/sh
# 본문과 보충 자료를 함께 조판한다. 서로의 번호를 .aux 에서 읽으므로 두 글을 번갈아 돌린다.
# 쓰는 법: SAGEJ=<sagej.cls 와 SageV.bst 가 있는 폴더> sh paper/simulation/scripts/build.sh
#
# sagej.cls 와 SageV.bst 는 SAGE의 것이고 고치거나 다시 나누어 주는 조건이 걸려 있어 저장소에 넣지 않는다.
# 받는 곳: SAGE의 저자 안내 페이지의 LaTeX 틀(sagepub.com). 같은 파일이 R 묶음 rticles 의
# rmarkdown/templates/sage/skeleton 에도 있다(sagev.bst 를 SageV.bst 로 이름만 바꾼다).
cd "$(dirname "$0")/.." || exit 1
if [ -n "$SAGEJ" ]; then export TEXINPUTS="$SAGEJ:" BSTINPUTS="$SAGEJ:"; fi
kpsewhich sagej.cls > /dev/null || { echo "sagej.cls 를 찾지 못했다. 이 파일의 머리말을 보라." >&2; exit 1; }
run() { pdflatex -interaction=nonstopmode "$1" > /dev/null; }
run main; run supplement
bibtex -terse main; bibtex -terse supplement
for i in 1 2 3; do run main; run supplement; done
for f in main supplement; do
  echo "== $f: $(pdfinfo $f.pdf | grep Pages)"
  grep -n "^!\|undefined\|Overfull\|multiply" $f.log
done
exit 0
