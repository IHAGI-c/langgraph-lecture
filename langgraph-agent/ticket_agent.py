"""이커머스 고객지원 티켓 에이전트.

triage(분류) → Send 병렬 조회(policy/order/history) → evidence fan-in
→ draft(초안) → risk_gate(코드 판정 + Command 라우팅)
→ high/medium이면 interrupt() 사람 승인 → send
"""

import os
from typing import Literal

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command, Send, interrupt
from pydantic import BaseModel, Field
from typing_extensions import TypedDict, Annotated

load_dotenv()

# "provider:model" 형식 — bedrock_converse / anthropic / openai 모두 지원 (.env.example 참고)
MODEL = os.getenv("MODEL", "bedrock_converse:us.anthropic.claude-sonnet-5")
model = init_chat_model(MODEL)


# ── 1. triage 스키마 ──────────────────────────────────────────────
class Triage(BaseModel):
    """고객 지원 티켓 분류 결과."""

    category: Literal["refund", "cancel", "shipping", "product_qa", "other"]
    urgency: Literal["low", "medium", "high"]
    evidence_sources: list[Literal["policy", "order", "history"]] = Field(
        description="답변 작성에 실제로 필요한 데이터 소스만 고른다"
    )


# ── 3. evidence fan-in reducer ───────────────────────────────────
def merge_evidence(a: dict, b: dict) -> dict:
    return {**a, **b}


class TicketState(TypedDict):
    ticket: str
    triage: dict
    evidence: Annotated[dict, merge_evidence]
    draft: str
    risk: str
    status: str


# ── 노드 ─────────────────────────────────────────────────────────
def triage_node(state: TicketState):
    t = model.with_structured_output(Triage).invoke(
        f"다음 고객 지원 티켓을 분류하라.\n\n티켓: {state['ticket']}"
    )
    return {"triage": t.model_dump()}


# 2. evidence_sources에 따라 필요한 소스만 병렬 fan-out
def fan_out(state: TicketState):
    sources = state["triage"]["evidence_sources"]
    if not sources:
        return "draft"
    return [Send(f"lookup_{s}", {"ticket": state["ticket"]}) for s in sources]


# ponytail: 실서비스에선 DB/API 조회 — 여기선 canned data
def lookup_policy(state: dict):
    return {"evidence": {"policy": "환불/취소는 수령 후 7일 이내 가능. 단순 변심 시 배송비 고객 부담, 불량은 판매자 부담."}}


def lookup_order(state: dict):
    return {"evidence": {"order": "주문 #1042: 무선 이어폰 1개, 39,000원, 2026-08-10 배송 완료."}}


def lookup_history(state: dict):
    return {"evidence": {"history": "최근 6개월 문의 1건(배송 지연), 환불 이력 없음, VIP 아님."}}


def draft_node(state: TicketState):
    msg = model.invoke(
        "아래 고객 지원 티켓에 대한 답변 초안을 작성하라. "
        "근거 자료에 없는 내용은 약속하지 마라.\n\n"
        f"티켓: {state['ticket']}\n"
        f"분류: {state['triage']}\n"
        f"근거: {state.get('evidence', {})}"
    )
    return {"draft": str(msg.text)}


# ── 4. risk_gate: 위험 등급표는 코드로 판정, Command로 라우팅 ─────
RISK_TABLE = {  # 되돌릴 수 없는 액션일수록 높음
    "refund": "high",
    "cancel": "high",
    "shipping": "medium",
    "product_qa": "low",
    "other": "low",
}


def risk_gate(state: TicketState) -> Command[Literal["human_approval", "send"]]:
    risk = RISK_TABLE[state["triage"]["category"]]
    goto = "human_approval" if risk in ("high", "medium") else "send"
    return Command(update={"risk": risk}, goto=goto)


# ── 5. high/medium이면 사람 승인 ─────────────────────────────────
def human_approval(state: TicketState) -> Command[Literal["send", "__end__"]]:
    # interrupt()보다 앞의 코드는 재개 시 다시 실행됨 — 부수효과 금지
    decision = interrupt({
        "risk": state["risk"],
        "category": state["triage"]["category"],
        "urgency": state["triage"]["urgency"],
        "draft": state["draft"],
        "how_to_resume": 'Command(resume={"approved": bool, "edited_draft": str|생략})',
    })
    if decision.get("approved"):
        return Command(
            update={"draft": decision.get("edited_draft", state["draft"])},
            goto="send",
        )
    return Command(update={"status": "rejected"}, goto=END)


def send_node(state: TicketState):
    # ponytail: 실제 발송 대신 출력 — 연동 시 교체
    print(f"\n[SEND/{state['risk']}] {state['draft'][:300]}")
    return {"status": "sent"}


# ── 6. 그래프 (체크포인터는 호출부에서 주입) ─────────────────────
def build_graph(checkpointer=None):
    b = StateGraph(TicketState)
    b.add_node("triage", triage_node)
    b.add_node("lookup_policy", lookup_policy)
    b.add_node("lookup_order", lookup_order)
    b.add_node("lookup_history", lookup_history)
    b.add_node("draft", draft_node)
    b.add_node("risk_gate", risk_gate)
    b.add_node("human_approval", human_approval)
    b.add_node("send", send_node)

    b.add_edge(START, "triage")
    b.add_conditional_edges(
        "triage", fan_out, ["lookup_policy", "lookup_order", "lookup_history", "draft"]
    )
    for s in ("policy", "order", "history"):
        b.add_edge(f"lookup_{s}", "draft")
    b.add_edge("draft", "risk_gate")  # risk_gate/human_approval은 Command로 동적 라우팅
    b.add_edge("send", END)
    return b.compile(checkpointer=checkpointer)
