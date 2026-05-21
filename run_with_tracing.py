"""Production 통합본 실행 스크립트 — LangSmith 추적 + 추적 ID 출력."""

import argparse
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

# .env를 crew 모듈 import 전에 먼저 로드해 LLM 환경변수를 반영한다
load_dotenv(Path(__file__).resolve().parent / ".env")

# m6 패키지 import 경로 설정
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from crew.production_setup import run_triage


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="M6 Production 통합본 실행 (LangSmith 추적 포함)"
    )
    p.add_argument(
        "--diff", required=True,
        help="build diff 파일 경로"
    )
    p.add_argument(
        "--build-id", required=True,
        help="빌드 식별자"
    )
    p.add_argument(
        "--no-slack", action="store_true",
        help="Slack 알림을 비활성화"
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    load_dotenv()

    if not os.getenv("GOOGLE_API_KEY") and not os.getenv("OPENAI_API_KEY", "").startswith("sk-"):
        print("[ERROR] GOOGLE_API_KEY 환경변수가 필요합니다.")
        return 1

    # 추적 ID 생성
    trace_id = (
        f"build-{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}-"
        f"{uuid.uuid4().hex[:6]}"
    )
    os.environ["LANGCHAIN_TRACE_ID"] = trace_id
    print(f"[trace_id] {trace_id}")
    print(f"[input   ] diff={args.diff}")
    print(f"[input   ] build_id={args.build_id}")
    print()

    try:
        report = run_triage(
            diff_path=args.diff,
            build_id=args.build_id,
            notify_slack=not args.no_slack,
        )
    except Exception as e:
        print(f"[FATAL] {type(e).__name__}: {e}")
        return 2

    # LangSmith 대시보드 URL
    project = os.getenv("LANGCHAIN_PROJECT", "build-triage-prod")
    dashboard_url = (
        f"https://smith.langchain.com/o/_/projects/p/{project}"
        f"?searchModel={{\"filter\":\"trace_id={trace_id}\"}}"
    )
    print()
    print("=" * 60)
    print(f"[decision ] {report.decision.value}  (P{report.priority})")
    print(f"[confidence] {report.confidence}")
    print(f"[fix-hrs  ] {report.estimated_fix_hours}")
    print(f"[summary  ] {report.summary[:120]}")
    print()
    print(f"[dashboard] {dashboard_url}")
    print("=" * 60)

    return 0 if not report.is_blocking() else 1


if __name__ == "__main__":
    sys.exit(main())
