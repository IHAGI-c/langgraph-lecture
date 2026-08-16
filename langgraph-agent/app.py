"""고객지원 티켓 에이전트 웹 데모.

실행: .venv/bin/streamlit run app.py
"""

import sqlite3
import uuid

import streamlit as st
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from ticket_agent import build_graph

st.set_page_config(page_title="티켓 에이전트", page_icon="🎫")


@st.cache_resource
def get_graph():
    # ponytail: Streamlit 재실행마다 커넥션 재생성 방지 — 프로세스당 1개
    conn = sqlite3.connect("checkpoints.db", check_same_thread=False)
    return build_graph(SqliteSaver(conn))


graph = get_graph()

if "thread_id" not in st.session_state:
    st.session_state.thread_id = None


def config():
    return {"configurable": {"thread_id": st.session_state.thread_id}}


st.title("🎫 고객지원 티켓 에이전트")
st.caption("triage → 병렬 조회 → 초안 → 위험 판정 → (사람 승인) → 발송")

with st.form("ticket_form"):
    ticket = st.text_area("티켓 내용", "수령한 이어폰이 불량입니다. 환불해 주세요.")
    submitted = st.form_submit_button("접수", type="primary")

if submitted and ticket.strip():
    st.session_state.thread_id = f"web-{uuid.uuid4().hex[:8]}"
    with st.spinner("분류 → 근거 조회 → 초안 작성 중..."):
        graph.invoke({"ticket": ticket, "evidence": {}}, config())

if st.session_state.thread_id:
    # 세션 상태가 아니라 체크포인트에서 읽음 → 새로고침/재시작에도 승인 대기 유지
    snap = graph.get_state(config())
    values = snap.values

    if values.get("triage"):
        t = values["triage"]
        c1, c2, c3 = st.columns(3)
        c1.metric("분류", t["category"])
        c2.metric("긴급도", t["urgency"])
        c3.metric("위험 등급", values.get("risk", "-"))
        with st.expander(f"조회된 근거 ({', '.join(t['evidence_sources']) or '없음'})"):
            st.json(values.get("evidence", {}))

    if snap.interrupts:
        st.warning("⏸ 사람 승인 대기 중 — 새로고침·재배포에도 checkpoints.db에 유지됩니다.")
        payload = snap.interrupts[0].value
        edited = st.text_area("답변 초안 (수정 후 승인 가능)", payload["draft"], height=280)
        col_ok, col_no = st.columns(2)
        if col_ok.button("✅ 승인 후 발송", type="primary", use_container_width=True):
            with st.spinner("발송 중..."):
                graph.invoke(
                    Command(resume={"approved": True, "edited_draft": edited}), config()
                )
            st.rerun()
        if col_no.button("❌ 반려", use_container_width=True):
            graph.invoke(Command(resume={"approved": False}), config())
            st.rerun()
    elif values.get("status") == "sent":
        st.success("✅ 고객에게 발송 완료")
        st.markdown(values["draft"])
    elif values.get("status") == "rejected":
        st.error("❌ 반려됨 — 상담원이 직접 처리합니다.")
