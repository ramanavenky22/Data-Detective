"""Pipeline stages: direct generation, planner -> executor (tools), and the critic.

Stages receive only the question (and, for critique, the SQL under review). They never see
a benchmark case dict, so ground-truth fields cannot reach a prompt.
"""

from __future__ import annotations

import json

import prompts
from llm import LLM, parse_json
from tools import ToolBox, execute, read_only_connection, schema_text

MAX_TOOL_STEPS = 10
TOOL_NAMES = {spec["function"]["name"] for spec in ToolBox.SPECS}


def _parse_arguments(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else {}
    except json.JSONDecodeError:
        return {}


def _text_tool_calls(content: str) -> list[tuple[str, dict]]:
    """Small local models sometimes write tool calls as JSON text (one or more objects)."""
    decoder = json.JSONDecoder()
    calls, index = [], 0
    content = content.replace("```json", "").replace("```", "")
    while (start := content.find("{", index)) != -1:
        try:
            value, index = decoder.raw_decode(content, start)
        except json.JSONDecodeError:
            index = start + 1
            continue
        name = value.get("name") or value.get("tool") if isinstance(value, dict) else None
        if isinstance(name, str):
            calls.append((name, _parse_arguments(value.get("arguments") or value.get("parameters") or {})))
    return calls


def tool_loop(llm: LLM, stage: str, messages: list[dict], toolbox: ToolBox, submit_spec: dict,
              role: str, required_key: str) -> tuple[dict, list[dict]]:
    """Let the model call tools until it calls the submit tool; return its arguments and the transcript."""
    submit_name = submit_spec["function"]["name"]
    specs = ToolBox.SPECS + [submit_spec]
    for _ in range(MAX_TOOL_STEPS):
        reply = llm.chat(stage, messages, tools=specs)
        messages.append(reply)

        if reply.get("tool_calls"):
            for call in reply["tool_calls"]:
                name = call["function"]["name"]
                arguments = _parse_arguments(call["function"]["arguments"])
                if name == submit_name:
                    return arguments, messages
                result = toolbox.call(name, arguments, role)
                messages.append({"role": "tool", "tool_call_id": call["id"],
                                 "content": json.dumps(result, default=str)})
            continue

        text_calls = _text_tool_calls(reply["content"])
        results = []
        for name, arguments in text_calls:
            if name == submit_name and not results:
                return arguments, messages
            if name in TOOL_NAMES:
                result = toolbox.call(name, arguments, role)
                results.append(f"Result of {name}({json.dumps(arguments)}):\n{json.dumps(result, default=str)}")
        if results:
            # A submit written alongside tool calls is ignored: the model has not seen these results yet.
            messages.append({"role": "user", "content": "\n\n".join(results)})
            continue
        try:
            value = parse_json(reply["content"])
            if required_key in value:
                return value, messages
        except ValueError:
            pass
        messages.append({"role": "user", "content": f"Continue using the tools, or call {submit_name} when done."})

    fields = ", ".join(f'"{k}"' for k in submit_spec["function"]["parameters"]["required"])
    messages.append({"role": "user", "content": (
        f"Tool budget exhausted. Reply now with only a JSON object with the keys {fields} "
        f"(the arguments of {submit_name}).")})
    reply = llm.chat(stage, messages, json_mode=True)
    messages.append(reply)
    return parse_json(reply["content"]), messages


def generate_direct(llm: LLM, question: str) -> dict:
    """Rung 1: one call, no tools. The system executes the SQL the model writes."""
    reply = llm.chat("direct", prompts.direct_messages(question, schema_text()), json_mode=True)
    output = parse_json(reply["content"])
    sql = str(output.get("sql") or "")
    return {"sql": sql, "reasoning": output.get("reasoning", ""),
            "execution": execute(read_only_connection(), sql)}


def generate_with_tools(llm: LLM, question: str) -> dict:
    """Rung 2: planner writes steps, executor explores and queries with tools, then submits."""
    schema = schema_text()
    plan_reply = llm.chat("planner", prompts.planner_messages(question, schema), json_mode=True)
    plan = parse_json(plan_reply["content"]).get("plan") or []
    plan = [str(step) for step in plan] if isinstance(plan, list) else [str(plan)]

    toolbox = ToolBox()
    submission, _ = tool_loop(llm, "executor", prompts.executor_messages(question, schema, plan),
                              toolbox, prompts.SUBMIT_ANSWER_SPEC, role="executor", required_key="sql")
    sql = str(submission.get("sql") or submission.get("query") or "")
    return {"plan": plan, "sql": sql, "answer": submission.get("answer", ""),
            "reasoning": submission.get("reasoning", ""), "trace": toolbox.trace,
            "execution": execute(read_only_connection(), sql)}


def _normalize_verdict(raw: dict) -> dict:
    verdict = str(raw.get("verdict", "")).strip().lower()
    issues = raw.get("issues") if isinstance(raw.get("issues"), list) else []
    revised = raw.get("revised_sql")
    revised = revised.strip() if isinstance(revised, str) and revised.strip().lower() not in ("", "null", "none") else None
    try:
        confidence = float(raw.get("confidence"))
    except (TypeError, ValueError):
        confidence = None
    return {"flagged": verdict == "incorrect", "verdict": verdict, "issues": issues,
            "explanation": raw.get("explanation", ""), "revised_sql": revised, "confidence": confidence}


def critique(llm: LLM, question: str, sql: str, *, style: str = "checklist", with_tools: bool = False,
             analysis_context: dict | None = None, evidence: list[dict] | None = None,
             stage: str = "critic") -> dict:
    """Rung 3: an LLM critic judges a query; optionally revises it.

    analysis_context makes this self-critique (the model reviews its own plan, trace and SQL).
    evidence shows the critic deterministic check results (evidence-informed ablation).
    """
    execution = execute(read_only_connection(), sql)
    messages = prompts.critic_messages(question, schema_text(), sql, execution, style=style,
                                       with_tools=with_tools, analysis_context=analysis_context,
                                       evidence=evidence)
    trace: list[dict] = []
    if with_tools:
        toolbox = ToolBox()
        raw, _ = tool_loop(llm, stage, messages, toolbox, prompts.SUBMIT_VERDICT_SPEC,
                           role="critic", required_key="verdict")
        trace = toolbox.trace
    else:
        reply = llm.chat(stage, messages, json_mode=True)
        raw = parse_json(reply["content"])
    result = _normalize_verdict(raw)
    result["reviewed_execution"] = execution
    result["trace"] = trace
    if result["revised_sql"]:
        result["revised_execution"] = execute(read_only_connection(), result["revised_sql"])
    return result


MAX_REPAIR_ROUNDS = 2


def verify_and_repair(llm: LLM, question: str, sql: str, spec: dict, verifier_connection) -> dict:
    """Hybrid: the deterministic verifier judges the query; if it fails, the model repairs it
    from the failed checks' evidence, and the repaired query is verified again.

    The verifier sees only the query and the question's verification_spec, never ground truth.
    """
    from verifier import verify  # benchmark/ is on sys.path when run from run.py

    rounds = []
    current = sql
    for round_no in range(MAX_REPAIR_ROUNDS + 1):
        verdict = verify(verifier_connection, current, spec)
        failed = [c for c in verdict.to_dict()["checks"] if c["status"] == "fail"]
        rounds.append({"round": round_no, "sql": current, "flagged": verdict.flagged, "failed_checks": failed})
        if not verdict.flagged or round_no == MAX_REPAIR_ROUNDS:
            break
        execution = execute(read_only_connection(), current)
        reply = llm.chat("repair", prompts.repair_messages(question, schema_text(), current, execution, failed),
                         json_mode=True)
        output = parse_json(reply["content"])
        rounds[-1]["explanation"] = output.get("explanation", "")
        revised = str(output.get("sql") or "").strip()
        if not revised or revised == current:
            break
        current = revised
    return {"initial_sql": sql, "final_sql": current, "initially_flagged": rounds[0]["flagged"],
            "finally_flagged": rounds[-1]["flagged"], "repair_rounds": len(rounds) - 1, "rounds": rounds,
            "execution": execute(read_only_connection(), current)}
