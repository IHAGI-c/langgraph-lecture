# 티켓 에이전트 그래프

`build_graph().get_graph().draw_mermaid()` 출력 (실선 = 고정 엣지, 점선 = 조건부/Command 라우팅).

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	triage(triage)
	lookup_policy(lookup_policy)
	lookup_order(lookup_order)
	lookup_history(lookup_history)
	draft(draft)
	risk_gate(risk_gate)
	human_approval(human_approval)
	send(send)
	__end__([<p>__end__</p>]):::last
	__start__ --> triage;
	draft --> risk_gate;
	human_approval -.-> __end__;
	human_approval -.-> send;
	lookup_history --> draft;
	lookup_order --> draft;
	lookup_policy --> draft;
	risk_gate -.-> human_approval;
	risk_gate -.-> send;
	triage -.-> draft;
	triage -.-> lookup_history;
	triage -.-> lookup_order;
	triage -.-> lookup_policy;
	send --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

## 경로 설명

- **triage → lookup_\***: `evidence_sources`에 포함된 소스만 `Send()`로 병렬 실행. 비어 있으면 draft로 직행.
- **lookup_\* → draft**: 병렬 결과는 `evidence` dict-merge reducer로 fan-in.
- **risk_gate**: `RISK_TABLE` 코드 판정 후 `Command`로 분기 — high/medium → `human_approval`, low → `send`.
- **human_approval**: `interrupt()`로 정지(체크포인터에 저장). `approved=True` → send, `False` → end.
