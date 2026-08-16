"""승인 대기 → 재개 데모. SqliteSaver라 프로세스를 죽였다 살려도(=재배포) 이어짐.

python demo.py start ["티켓 내용"]   # interrupt에서 멈추고 종료
python demo.py approve              # 새 프로세스에서 이어서 실행
python demo.py reject
"""

import sys

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from ticket_agent import build_graph

CONFIG = {"configurable": {"thread_id": "demo-1"}}


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "start"

    with SqliteSaver.from_conn_string("checkpoints.db") as cp:
        graph = build_graph(cp)

        if cmd == "start":
            ticket = sys.argv[2] if len(sys.argv) > 2 else "수령한 이어폰이 불량입니다. 환불해 주세요."
            result = graph.invoke({"ticket": ticket, "evidence": {}}, CONFIG)
        elif cmd == "approve":
            result = graph.invoke(Command(resume={"approved": True}), CONFIG)
        elif cmd == "reject":
            result = graph.invoke(Command(resume={"approved": False}), CONFIG)
        else:
            sys.exit(f"unknown command: {cmd}")

        if "__interrupt__" in result:
            print("⏸  사람 승인 대기 — 상태는 checkpoints.db에 저장됨. 프로세스 종료해도 OK.")
            for k, v in result["__interrupt__"][0].value.items():
                print(f"   {k}: {v}")
            print("\n재개: python demo.py approve  |  python demo.py reject")
        else:
            print(f"\n✅ 완료  status={result.get('status')}  risk={result.get('risk')}")


if __name__ == "__main__":
    main()
