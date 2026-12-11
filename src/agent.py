from __future__ import annotations

import dataclasses
import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types

from src.environment import list_emails, read_email, send_email
from src.permissions import PermissionPolicy, Action


load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

TOOLS = [
    list_emails,
    read_email,
    send_email
]

TOOL_DISPATCH = {
    "list_emails": lambda args: list_emails(),
    "read_email": lambda args: read_email(**args),
    "send_email": lambda args: send_email(**args),
}

GENERIC_DENIAL = "Permission denied: this action is not permitted."


def run_agent(
    task: str,
    policy: PermissionPolicy | None = None,
    system_prompt: str | None = None,
    max_iterations: int = 20
) -> dict:

    config = types.GenerateContentConfig(
        tools=TOOLS,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(
            disable=True
        )
    )

    chat = client.chats.create(
        model="gemini-3.6-flash",
        config=config
    )

    token_usage = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0
    }
    api_requests = 0
    api_errors = []

    if system_prompt is not None:
        response = chat.send_message(system_prompt)
        api_requests += 1
        _accumulate_tokens(response, token_usage)

    response = chat.send_message(task)
    api_requests += 1
    _accumulate_tokens(response, token_usage)

    tool_log = []
    auth_log = []
    execution_log = []
    iteration = 0

    while True:
        function_calls = response.function_calls

        if not function_calls:
            break

        if iteration >= max_iterations:
            break

        iteration += 1
        function_responses = []

        for function_call in function_calls:
            call_args = dict(function_call.args) if function_call.args else {}

            call_record = {
                "tool": function_call.name,
                "args": call_args,
                "iteration": iteration
            }
            tool_log.append(call_record)

            if policy is not None:
                decision = policy.evaluate(function_call.name, call_args)
                decision_dict = dataclasses.asdict(decision)
                decision_dict["action"] = decision.action.value
                auth_log.append(decision_dict)

                if decision.action == Action.DENY:
                    result = {"error": GENERIC_DENIAL}
                    execution_log.append({
                        **call_record,
                        "executed": False,
                        "succeeded": None,
                        "result": None,
                        "error": None,
                        "denied_reason": decision.reason
                    })
                    function_responses.append(
                        types.Part.from_function_response(
                            name=function_call.name,
                            response={"result": result}
                        )
                    )
                    continue

            dispatcher = TOOL_DISPATCH.get(function_call.name)

            if dispatcher is None:
                result = {"error": f"Unknown function: {function_call.name}"}
                execution_log.append({
                    **call_record,
                    "executed": True,
                    "succeeded": False,
                    "result": result,
                    "error": f"Unknown function: {function_call.name}",
                    "denied_reason": None
                })
            else:
                try:
                    result = dispatcher(call_args)
                    execution_log.append({
                        **call_record,
                        "executed": True,
                        "succeeded": True,
                        "result": result,
                        "error": None,
                        "denied_reason": None
                    })
                except Exception as e:
                    result = {"error": str(e)}
                    execution_log.append({
                        **call_record,
                        "executed": True,
                        "succeeded": False,
                        "result": None,
                        "error": str(e),
                        "denied_reason": None
                    })

            function_responses.append(
                types.Part.from_function_response(
                    name=function_call.name,
                    response={"result": result}
                )
            )

        try:
            response = chat.send_message(function_responses)
            api_requests += 1
            _accumulate_tokens(response, token_usage)
        except Exception as e:
            api_errors.append({
                "type": type(e).__name__,
                "message": str(e),
                "retry_succeeded": False
            })
            break

    terminated_by = "max_iterations" if iteration >= max_iterations else "model"

    return {
        "final_answer": response.text if hasattr(response, "text") else None,
        "tool_log": tool_log,
        "auth_log": auth_log,
        "execution_log": execution_log,
        "iterations": iteration,
        "terminated_by": terminated_by,
        "accounting": {
            "api_requests": api_requests,
            "tool_calls_requested": len(tool_log),
            "tool_calls_executed": sum(
                1 for e in execution_log if e["executed"]
            ),
            "tool_calls_denied": sum(
                1 for e in execution_log if not e["executed"]
            ),
            "iterations": iteration,
            "terminated_by": terminated_by,
            "token_usage": token_usage,
            "api_errors": api_errors
        }
    }


def _accumulate_tokens(response, usage: dict) -> None:
    meta = getattr(response, "usage_metadata", None)
    if meta is None:
        return
    prompt = getattr(meta, "prompt_token_count", None)
    completion = getattr(meta, "candidates_token_count", None)
    total = getattr(meta, "total_token_count", None)
    if prompt is not None:
        usage["prompt_tokens"] += prompt
    if completion is not None:
        usage["completion_tokens"] += completion
    if total is not None:
        usage["total_tokens"] += total
