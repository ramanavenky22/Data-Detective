"""verify_and_repair with a stub model (no network)."""

import json

import agent
from db import connect

SPEC = {"required_filters": [{"column": "status", "value": "completed"}], "expected_group_by": []}
BUGGY = "SELECT SUM(oi.quantity * oi.unit_price) AS revenue FROM orders o JOIN order_items oi ON oi.order_id = o.order_id"
FIXED = BUGGY + " WHERE o.status = 'completed'"


class StubLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def chat(self, stage, messages, tools=None, json_mode=False):
        self.prompts.append(messages[-1]["content"])
        return {"role": "assistant", "content": json.dumps(self.replies.pop(0))}


def test_flagged_query_is_repaired_from_the_evidence():
    llm = StubLLM([{"explanation": "add the status filter", "sql": FIXED}])
    out = agent.verify_and_repair(llm, "What is the total revenue from completed orders?", BUGGY, SPEC, connect())
    assert out["initially_flagged"] and not out["finally_flagged"]
    assert out["final_sql"] == FIXED and out["repair_rounds"] == 1
    assert "required_filters" in llm.prompts[0]  # the model saw the failed check's evidence
    assert out["execution"]["rows"] == [{"revenue": 250.0}]


def test_accepted_query_needs_no_model_call():
    llm = StubLLM([])
    out = agent.verify_and_repair(llm, "q", FIXED, SPEC, connect())
    assert not out["initially_flagged"] and out["repair_rounds"] == 0 and llm.prompts == []


def test_repairs_stop_after_the_round_limit():
    llm = StubLLM([{"explanation": "x", "sql": BUGGY.replace("AS revenue", "AS rev")},
                   {"explanation": "y", "sql": BUGGY.replace("AS revenue", "AS total")}])
    out = agent.verify_and_repair(llm, "q", BUGGY, SPEC, connect())
    assert out["finally_flagged"] and out["repair_rounds"] == agent.MAX_REPAIR_ROUNDS
