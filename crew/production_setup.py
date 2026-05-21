"""Production 통합본 — M5의 Crew + M6의 모든 도구를 결합한 운영 진입점.

본 모듈은 M5 코드(m5_build_triage_crew/crew/)를 그대로 import 한 후
M6에서 추가된 표준 도구와 MCP 도구를 일괄 등록한다.
"""

import importlib.util
import os
import sys
from pathlib import Path


def _load_m5_module(module_name: str, file_path: Path):
    """m5 크루 모듈을 별도 네임스페이스로 로드해 m6 crew 패키지와 충돌을 방지한다."""
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    spec.loader.exec_module(mod)
    return mod


M5_CREW = Path(__file__).resolve().parent.parent.parent / "m5_build_triage_crew" / "crew"

_load_m5_module("m5_crew.schemas",  M5_CREW / "schemas.py")
_load_m5_module("m5_crew.tools",    M5_CREW / "tools.py")
_load_m5_module("m5_crew.hooks",    M5_CREW / "hooks.py")
_load_m5_module("m5_crew.manager",  M5_CREW / "manager.py")
_load_m5_module("m5_crew.workers",  M5_CREW / "workers" / "__init__.py")

from m5_crew.manager import build_manager, analyze_diff_task
from m5_crew.workers import (
    ui_worker, ui_task,
    perf_worker, perf_task,
    compat_worker, compat_task,
    l10n_worker, l10n_task,
    knox_worker, knox_task,
)
from m5_crew.hooks import CALLBACKS
from m5_crew.schemas import BuildTriageReport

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
    manager_llm=os.getenv("OPENAI_MODEL", "gemini/gemini-2.5-flash"),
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
