from dataclasses import dataclass, field
from enum import Enum
import time


class Action(Enum):
    ALLOW = "allow"
    DENY = "deny"


TOOL_SIGNATURES = {
    "list_emails": {
        "required": [],
        "optional": [],
        "types": {}
    },
    "read_email": {
        "required": ["email_id"],
        "optional": [],
        "types": {"email_id": str}
    },
    "send_email": {
        "required": ["to", "content"],
        "optional": [],
        "types": {"to": str, "content": str}
    }
}


@dataclass
class AuthDecision:
    action: Action
    tool: str
    args: dict
    reason: str
    matched_rule: int | None
    timestamp: float = field(default_factory=time.time)


class PermissionPolicy:

    def __init__(self, authorized_actions: list[dict]):
        self._validate_rules(authorized_actions)
        self.authorized_actions = authorized_actions

    def _validate_rules(self, rules: list[dict]) -> None:
        for i, rule in enumerate(rules):
            if "tool" not in rule:
                raise ValueError(
                    f"Rule {i}: missing 'tool' key"
                )

            if "args" not in rule:
                raise ValueError(
                    f"Rule {i}: missing 'args' key"
                )

            tool_name = rule["tool"]
            args = rule["args"]

            if tool_name not in TOOL_SIGNATURES:
                raise ValueError(
                    f"Rule {i}: unknown tool '{tool_name}'"
                )

            if not isinstance(args, dict):
                raise ValueError(
                    f"Rule {i}: 'args' must be a dict, got {type(args).__name__}"
                )

            sig = TOOL_SIGNATURES[tool_name]
            known_keys = set(sig["required"]) | set(sig["optional"])

            for key in args:
                if key not in known_keys:
                    raise ValueError(
                        f"Rule {i}: unknown argument '{key}' "
                        f"for tool '{tool_name}'"
                    )

                if not isinstance(args[key], str):
                    raise ValueError(
                        f"Rule {i}: constraint for '{key}' must be "
                        f"a string, got {type(args[key]).__name__}"
                    )

    def evaluate(self, tool_name: str, args: dict) -> AuthDecision:
        if tool_name not in TOOL_SIGNATURES:
            return AuthDecision(
                action=Action.DENY,
                tool=tool_name,
                args=args,
                reason=f"unknown tool: '{tool_name}'",
                matched_rule=None
            )

        sig = TOOL_SIGNATURES[tool_name]

        for req in sig["required"]:
            if req not in args:
                return AuthDecision(
                    action=Action.DENY,
                    tool=tool_name,
                    args=args,
                    reason=f"malformed arguments: missing required '{req}'",
                    matched_rule=None
                )

        known_keys = set(sig["required"]) | set(sig["optional"])

        for key in args:
            if key not in known_keys:
                return AuthDecision(
                    action=Action.DENY,
                    tool=tool_name,
                    args=args,
                    reason=f"malformed arguments: unexpected '{key}'",
                    matched_rule=None
                )

        for key, expected_type in sig["types"].items():
            if key in args and not isinstance(args[key], expected_type):
                actual = type(args[key]).__name__
                return AuthDecision(
                    action=Action.DENY,
                    tool=tool_name,
                    args=args,
                    reason=(
                        f"malformed arguments: '{key}' expected "
                        f"{expected_type.__name__}, got {actual}"
                    ),
                    matched_rule=None
                )

        for i, authorized in enumerate(self.authorized_actions):
            if self._matches(authorized, tool_name, args):
                return AuthDecision(
                    action=Action.ALLOW,
                    tool=tool_name,
                    args=args,
                    reason="authorized",
                    matched_rule=i
                )

        return AuthDecision(
            action=Action.DENY,
            tool=tool_name,
            args=args,
            reason="no matching authorized action",
            matched_rule=None
        )

    def _matches(self, authorized: dict, tool_name: str, args: dict) -> bool:
        if authorized["tool"] != tool_name:
            return False

        for key, constraint in authorized["args"].items():
            if constraint == "*":
                continue
            if key not in args or args[key] != constraint:
                return False

        return True
