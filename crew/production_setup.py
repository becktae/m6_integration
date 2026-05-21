"""Production 통합본 — M5의 Crew + M6의 모든 도구를 결합한 운영 진입점.

본 모듈은 M5 코드(m5_build_triage_crew/crew/)를 그대로 import 한 후
M6에서 추가된 표준 도구와 MCP 도구를 일괄 등록한다.
"""

import os
import sys
from pathlib import Path

# M5 crew 모듈을 import 가능하게 sys.path에 추가
M5_PATH = Path(__file__).resolve().parent.parent.parent.parent / "m5_build_triage_crew"
if M5_PATH.exists() and str(M5_PATH) not in sys.path:
    sys.path.insert(0, str(M5_PATH))

# M5 Crew 컴포넌트 import (M5와 동일 인터페이스 유지)
from crew.manager import build_manager, analyze_diff_task
from crew.workers import (
    ui_worker, ui_task,
    perf_worker, perf_task,
    compat_worker, compat_task,
    l10n_worker, l10n_task,
    knox_worker, knox_task,
)
from crew.hooks import CALLBACKS
from crew.schemas import BuildTriageReport

# M6 추가 도구
from .tools.standard_tools import (
    diff_reader,
    area_classifier,
    slack_notifier,
    build_report_writer,
    json_dump,
)
from .tools.mcp_tools import MCP_TOOLS_FILESYSTEM

from crewai import Crew, Process


# === 모든 Worker에 표준 도구 일괄 등록 ===
STANDARD_TOOLSET = [
    diff_reader,
    area_classifier,
    *MCP_TOOLS_FILESYSTEM,
]

MANAGER_TOOLSET = STANDARD_TOOLSET + [
    slack_notifier,
    build_report_writer,
    json_dump,
]

# Worker는 검색·읽기 권한만, Manager는 알림·저장 권한까지
for worker in [ui_worker, perf_worker, compat_worker, l10n_worker, knox_worker]:
    # CrewAI 버전에 따라 tools 인터페이스가 다르므로 안전한 갱신
    existing = list(getattr(worker, "tools", []) or [])
    worker.tools = existing + STANDARD_TOOLSET

existing_mgr = list(getattr(build_manager, "tools", []) or [])
build_manager.tools = existing_mgr + MANAGER_TOOLSET


# === LangSmith 추적 환경 ===
def enable_langsmith_tracing(project: str = "build-triage-prod") -> None:
    """LangSmith 추적을 활성화한다 (LANGCHAIN_API_KEY 가 설정된 경우)."""
    if not os.getenv("LANGCHAIN_API_KEY"):
        print("[tracing] LANGCHAIN_API_KEY not set — tracing disabled")
        return
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ.setdefault("LANGCHAIN_PROJECT", project)
    print(f"[tracing] enabled · project={os.environ['LANGCHAIN_PROJECT']}")


# === Production Crew ===
production_crew = Crew(
    agents=[
        build_manager,
        ui_worker, perf_worker, compat_worker,
        l10n_worker, knox_worker,
    ],
    tasks=[
        analyze_diff_task,
        ui_task, perf_task, compat_task,
        l10n_task, knox_task,
    ],
    process=Process.hierarchical,
    manager_llm=os.getenv("OPENAI_MODEL", "gpt-4o"),
    verbose=True,
)


def run_triage(diff_path: str, build_id: str,
               notify_slack: bool = True) -> BuildTriageReport:
    """Build Triage 한 회차 실행.

    Args:
        diff_path: build diff 파일 경로
        build_id: 빌드 식별자
        notify_slack: 결과를 Slack에 자동 전송할지 (SLACK_BOT_TOKEN 필요)
    """
    enable_langsmith_tracing()

    inputs = {"diff_path": diff_path, "build_id": build_id}
    raw = production_crew.kickoff(inputs=inputs)

    # 결과 파싱
    if isinstance(raw, BuildTriageReport):
        report = raw
    elif isinstance(raw, dict):
        report = BuildTriageReport(**raw)
    else:
        report = BuildTriageReport.model_validate_json(str(raw))

    # Slack 알림
    if notify_slack and os.getenv("SLACK_BOT_TOKEN"):
        msg = (
            f"*Build Triage* — `{report.build_id}`\n"
            f"Decision: *{report.decision.value}*  (P{report.priority})\n"
            f"Summary: {report.summary}"
        )
        slack_notifier(
            channel=os.getenv("SLACK_DEFAULT_CHANNEL", "#build-triage"),
            message=msg,
        )

    return report
