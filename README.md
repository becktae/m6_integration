# m6_integration

M5에서 구축한 Build Triage Crew를 실제 운영(Production) 환경에 적합하도록 고도화한 통합본입니다. 외부 도구, MCP(Model Context Protocol), 그리고 관찰성(Observability) 기능이 결합된 실무 적용 모델입니다.

## 1. 프로젝트 개요
이 프로젝트는 단순한 에이전트 협업을 넘어, 기업 인프라와의 통합을 목표로 합니다. Filesystem을 통한 데이터 접근, Slack을 통한 실시간 알림, LangSmith를 활용한 정밀한 추적 등 운영 환경에서 요구되는 필수 기능들을 포함하고 있습니다.

## 2. 프로젝트 구조
```text
m6_integration/
├── crew/
│   ├── tools/
│   │   ├── standard_tools.py  # Slack 알림, 영역 분류 등 표준 도구 모음
│   │   └── mcp_tools.py       # MCP 서버(Filesystem 등) 연동 로직
│   └── production_setup.py    # 운영 환경용 Crew 구성 및 실행 모듈
├── run_with_tracing.py        # LangSmith 추적 기능이 강화된 CLI 실행기
├── mcp_config.json            # MCP 서버(Filesystem, GitHub, Slack) 설정
└── README.md                  # 운영 가이드
```

## 3. 주요 운영 고도화 포인트

### 3.1. MCP (Model Context Protocol) 연동
`mcp_config.json`과 `mcp_tools.py`를 통해 에이전트가 로컬 파일 시스템 및 외부 서비스(GitHub, Slack)와 상호작용할 수 있는 표준화된 통로를 제공합니다.

### 3.2. 다양한 외부 도구(Tools) 통합
*   **Slack Notifier**: 의사결정 결과를 지정된 채널로 즉시 전송합니다.
*   **Area Classifier**: 코드 변경 내역을 분석하여 영향 범위를 자동 분류합니다.

### 3.3. 강화된 관찰성 (Observability)
`run_with_tracing.py`는 매 실행마다 고유한 `trace_id`를 생성합니다. 종료 시 LangSmith 대시보드로 직결되는 URL을 출력하여 비용, 지연 시간, 토큰 사용량을 상세히 모니터링할 수 있습니다.

## 4. 시스템 워크플로우

```text
[ Trigger ]  ->  [ Production Crew ]  ->  [ External Systems ]
(Build ID)       (에이전트 군단)            - Slack (실시간 알림)
(Diff Path)      + MCP Tools              - LangSmith (추적 대시보드)
                 + Standard Tools         - File System (안전한 데이터 접근)
```

## 5. 실행 가이드

### 사전 준비
1. **MCP 서버 설치**: `npm install -g @modelcontextprotocol/server-filesystem`
2. **환경변수 설정**: `.env` 파일에 `OPENAI_API_KEY`, `LANGCHAIN_API_KEY`, `SLACK_BOT_TOKEN` 구성

### 실행
```bash
# LangSmith 추적 및 Slack 알림을 포함한 Production 모드 실행
python run_with_tracing.py --diff ../m5_build_triage_crew/sample_diff.txt --build-id GA-2026-05-20
```

## 6. 운영 시 추가 고려사항
*   **보안**: API 키는 HashiCorp Vault 등의 Secrets Manager를 통해 관리할 것을 권장합니다.
*   **비용 통제**: 분석 난이도에 따라 `manager_llm`을 `gpt-4o-mini`로 조정하여 비용을 절감할 수 있습니다.
*   **감사 로그(Audit Log)**: `hooks.py`에서 발생하는 JSON 로그를 ELK Stack이나 CloudWatch로 전송하여 중앙 집중화할 수 있습니다.
