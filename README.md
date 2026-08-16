# langgraph-lecture

LangGraph 강의 자료와 실습 프로젝트입니다. 이커머스 고객지원 티켓을 자동 처리하는 에이전트를 LangGraph로 구현합니다.

```
2026-08-14-langgraph-강의/   강의 슬라이드 (PDF)
langgraph-agent/             실습 프로젝트
```

## 티켓 에이전트

**티켓 분류 → 필요한 데이터만 병렬 조회 → 답변 초안 → 위험 판정 → (사람 승인) → 발송**

```mermaid
graph TD;
    __start__ --> triage;
    triage -.->|Send 병렬| lookup_policy & lookup_order & lookup_history;
    triage -.->|소스 불필요| draft;
    lookup_policy & lookup_order & lookup_history -->|evidence fan-in| draft;
    draft --> risk_gate;
    risk_gate -.->|high/medium| human_approval;
    risk_gate -.->|low| send;
    human_approval -.->|승인| send;
    human_approval -.->|반려| __end__;
    send --> __end__;
```

핵심 개념 (자세한 다이어그램: [GRAPH.md](langgraph-agent/GRAPH.md)):

| 개념 | 구현 |
|---|---|
| 구조화 분류 | Pydantic `Triage` 스키마 + `with_structured_output()` |
| 병렬 fan-out | `Send()` — triage가 고른 `evidence_sources`만 조회 |
| fan-in | `evidence` 필드에 dict-merge reducer |
| 코드 기반 위험 판정 | `RISK_TABLE` 조회 후 `Command(update, goto)` 라우팅 |
| 사람 승인 (HITL) | `interrupt()` / `Command(resume=...)` |
| 재배포 생존 | `SqliteSaver` 체크포인터 — 승인 대기 중 프로세스가 죽어도 재개 |

## 시작하기

```bash
cd langgraph-agent
python3.13 -m venv .venv && source .venv/bin/activate   # Python 3.10+
pip install -r requirements.txt
cp .env.example .env   # 사용할 provider의 MODEL·키 설정
```

`.env`의 `MODEL`은 `provider:model` 형식으로, 셋 중 하나를 선택합니다:

| Provider | MODEL 예시 | 자격증명 |
|---|---|---|
| AWS Bedrock | `bedrock_converse:us.anthropic.claude-sonnet-5` | AWS 자격증명 체인 |
| Claude API | `anthropic:claude-sonnet-5` | `ANTHROPIC_API_KEY` |
| OpenAI | `openai:gpt-5.5` | `OPENAI_API_KEY` |

## 실행

```bash
# 1) CLI 데모 — 승인 대기 → 프로세스 재시작 → 재개
python demo.py start "수령한 이어폰이 불량입니다. 환불해 주세요."
python demo.py approve    # 새 프로세스에서 이어서 실행 (reject도 가능)

# 2) 웹 데모 (Streamlit) — 접수/승인/반려/초안 수정
streamlit run app.py

# 3) 계산기 퀵스타트 (LangGraph 기초)
python agent.py
```

승인 대기 상태는 `checkpoints.db`에 저장되므로 새로고침·재시작 후에도 같은 thread로 이어집니다.
