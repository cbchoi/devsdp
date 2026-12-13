"""SESToPy 를 화면 없이 돌릴 때 알림 창이 멈추지 않게 하는 덧댐 (22 문서 1.1절: 알림 창 13곳).

run_sestopy.py 만 이 디렉터리를 PYTHONPATH 에 넣는다. 그 도구의 파일은 고치지 않는다.
QMessageBox 의 정적 함수와 exec_ 를 바꿔, 창을 띄우는 대신 내용을 표준 오류에 한 줄로 적고 확인을 누른 것으로 한다.
"""

import sys

try:
    from PyQt5 import QtWidgets
except Exception:                                            # noqa: BLE001  PyQt5 가 없으면 아무것도 하지 않는다
    QtWidgets = None

if QtWidgets is not None:
    Box = QtWidgets.QMessageBox

    def _log(kind, args):
        text = " | ".join(str(a) for a in args[1:3] if isinstance(a, str))
        sys.stderr.write(f"[SESTOPY-MESSAGE] {kind}: {text}\n")
        sys.stderr.flush()
        return Box.Ok

    for _kind in ("information", "warning", "critical", "question", "about"):
        setattr(Box, _kind, staticmethod(lambda *a, _k=_kind, **kw: _log(_k, a)))

    def _exec(self, *a, **kw):
        sys.stderr.write(f"[SESTOPY-MESSAGE] box: {self.windowTitle()} | {self.text()} | {self.informativeText()}\n")
        sys.stderr.flush()
        return Box.Ok

    Box.exec_ = _exec
    Box.exec = _exec
