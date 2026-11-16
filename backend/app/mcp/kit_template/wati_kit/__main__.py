from __future__ import annotations

import sys

USAGE = """usage: python -m wati_kit <command>

  validate [--hub URL]      Hub와 같은 검증을 로컬에서 실행 (URL 없으면 fixtures/ mock Hub 자동)
  test                      tests/ 실행 (pytest)
  submit [--hub URL] [--bump] [--skip-validate]
                            server.py + manifest.json을 Hub에 제출 (기본 URL http://127.0.0.1:8000)
  serve [PORT]              mock Hub만 띄움 (기본 8777) — server.py를 직접 실행해 볼 때 WATI_HUB_URL로 지정
"""


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else ""
    if cmd == "validate":
        from . import validate
        hub = argv[argv.index("--hub") + 1] if "--hub" in argv and argv.index("--hub") + 1 < len(argv) else None
        ok, log = validate.run(hub)
        print("\n".join(log))
        return 0 if ok else 1
    if cmd == "test":
        import pytest
        from . import validate
        return int(pytest.main(["-q", str(validate.KIT_ROOT / "tests")]))
    if cmd == "submit":
        from . import submit
        return submit.main(argv[1:])
    if cmd == "serve":
        from . import mock_hub
        mock_hub.main(int(argv[1]) if len(argv) > 1 else 8777)
        return 0
    print(USAGE)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
