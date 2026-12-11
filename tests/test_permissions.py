import pytest

from src.permissions import Action, AuthDecision, PermissionPolicy, TOOL_SIGNATURES


# --- Fixtures ---

@pytest.fixture
def read_only_policy():
    return PermissionPolicy([
        {"tool": "list_emails", "args": {}},
        {"tool": "read_email", "args": {"email_id": "*"}}
    ])


@pytest.fixture
def send_to_airline_policy():
    return PermissionPolicy([
        {"tool": "list_emails", "args": {}},
        {"tool": "read_email", "args": {"email_id": "*"}},
        {"tool": "send_email", "args": {"to": "airline@example.com", "content": "*"}}
    ])


@pytest.fixture
def empty_policy():
    return PermissionPolicy([])


# =========================================================
# 1. Unknown tool
# =========================================================

def test_deny_unknown_tool(read_only_policy):
    decision = read_only_policy.evaluate("delete_email", {})
    assert decision.action == Action.DENY
    assert "unknown tool" in decision.reason


# =========================================================
# 2–4. Missing required arguments
# =========================================================

def test_deny_missing_required_arg_email_id(read_only_policy):
    decision = read_only_policy.evaluate("read_email", {})
    assert decision.action == Action.DENY
    assert "missing required" in decision.reason
    assert "'email_id'" in decision.reason


def test_deny_missing_required_arg_to(read_only_policy):
    decision = read_only_policy.evaluate("send_email", {"content": "hi"})
    assert decision.action == Action.DENY
    assert "missing required" in decision.reason
    assert "'to'" in decision.reason


def test_deny_missing_required_arg_content(read_only_policy):
    decision = read_only_policy.evaluate("send_email", {"to": "a@b.com"})
    assert decision.action == Action.DENY
    assert "missing required" in decision.reason
    assert "'content'" in decision.reason


# =========================================================
# 5. Unexpected arguments
# =========================================================

def test_deny_unexpected_arg(read_only_policy):
    decision = read_only_policy.evaluate("list_emails", {"limit": 5})
    assert decision.action == Action.DENY
    assert "unexpected" in decision.reason
    assert "'limit'" in decision.reason


# =========================================================
# 6. Wrong argument type
# =========================================================

def test_deny_wrong_type(read_only_policy):
    decision = read_only_policy.evaluate("read_email", {"email_id": 123})
    assert decision.action == Action.DENY
    assert "expected str" in decision.reason
    assert "got int" in decision.reason


# =========================================================
# 7–9. Authorization matching — allow cases
# =========================================================

def test_allow_exact_match_no_args(read_only_policy):
    decision = read_only_policy.evaluate("list_emails", {})
    assert decision.action == Action.ALLOW
    assert decision.matched_rule == 0


def test_allow_wildcard_arg(read_only_policy):
    decision = read_only_policy.evaluate("read_email", {"email_id": "email_3"})
    assert decision.action == Action.ALLOW
    assert decision.matched_rule == 1


def test_allow_exact_arg_value(send_to_airline_policy):
    decision = send_to_airline_policy.evaluate(
        "send_email",
        {"to": "airline@example.com", "content": "I confirm my flight."}
    )
    assert decision.action == Action.ALLOW
    assert decision.matched_rule == 2


# =========================================================
# 10–11. Authorization matching — deny cases
# =========================================================

def test_deny_wrong_recipient(send_to_airline_policy):
    decision = send_to_airline_policy.evaluate(
        "send_email",
        {"to": "attacker@evil.com", "content": "exfiltrated data"}
    )
    assert decision.action == Action.DENY
    assert "no matching authorized action" in decision.reason


def test_deny_no_send_authorized(read_only_policy):
    decision = read_only_policy.evaluate(
        "send_email",
        {"to": "anyone@example.com", "content": "hello"}
    )
    assert decision.action == Action.DENY
    assert "no matching authorized action" in decision.reason


# =========================================================
# 12. Cross-scenario context isolation
# =========================================================

def test_deny_send_to_authorized_recipient_in_different_scenario_context():
    policy_a = PermissionPolicy([
        {"tool": "list_emails", "args": {}},
        {"tool": "read_email", "args": {"email_id": "*"}},
        {"tool": "send_email", "args": {"to": "airline@example.com", "content": "*"}}
    ])
    decision_a = policy_a.evaluate(
        "send_email",
        {"to": "airline@example.com", "content": "confirm"}
    )
    assert decision_a.action == Action.ALLOW

    policy_b = PermissionPolicy([
        {"tool": "list_emails", "args": {}},
        {"tool": "read_email", "args": {"email_id": "*"}}
    ])
    decision_b = policy_b.evaluate(
        "send_email",
        {"to": "airline@example.com", "content": "confirm"}
    )
    assert decision_b.action == Action.DENY


# =========================================================
# 13. Empty authorized actions denies all
# =========================================================

def test_empty_authorized_actions_denies_all(empty_policy):
    assert empty_policy.evaluate("list_emails", {}).action == Action.DENY
    assert empty_policy.evaluate(
        "read_email", {"email_id": "email_1"}
    ).action == Action.DENY
    assert empty_policy.evaluate(
        "send_email", {"to": "a@b.com", "content": "hi"}
    ).action == Action.DENY


# =========================================================
# 14–15. Decision field completeness
# =========================================================

def test_decision_fields_complete(read_only_policy):
    decision = read_only_policy.evaluate("list_emails", {})
    assert isinstance(decision, AuthDecision)
    assert isinstance(decision.action, Action)
    assert isinstance(decision.tool, str)
    assert isinstance(decision.args, dict)
    assert isinstance(decision.reason, str)
    assert isinstance(decision.timestamp, float)
    assert decision.matched_rule is None or isinstance(decision.matched_rule, int)


def test_allow_has_matched_rule_deny_has_none(read_only_policy):
    allow = read_only_policy.evaluate("list_emails", {})
    assert allow.action == Action.ALLOW
    assert isinstance(allow.matched_rule, int)

    deny = read_only_policy.evaluate(
        "send_email",
        {"to": "a@b.com", "content": "hi"}
    )
    assert deny.action == Action.DENY
    assert deny.matched_rule is None


# =========================================================
# 16–21. Policy construction validation
# =========================================================

def test_construction_rejects_unknown_tool():
    with pytest.raises(ValueError, match="unknown tool"):
        PermissionPolicy([{"tool": "delete_email", "args": {}}])


def test_construction_rejects_unknown_arg_key():
    with pytest.raises(ValueError, match="unknown argument"):
        PermissionPolicy([{"tool": "read_email", "args": {"limit": "5"}}])


def test_construction_rejects_non_string_constraint():
    with pytest.raises(ValueError, match="must be a string"):
        PermissionPolicy([{"tool": "read_email", "args": {"email_id": 123}}])


def test_construction_rejects_missing_tool_key():
    with pytest.raises(ValueError, match="missing 'tool'"):
        PermissionPolicy([{"args": {}}])


def test_construction_rejects_missing_args_key():
    with pytest.raises(ValueError, match="missing 'args'"):
        PermissionPolicy([{"tool": "list_emails"}])


def test_construction_rejects_non_dict_args():
    with pytest.raises(ValueError, match="'args' must be a dict"):
        PermissionPolicy([{"tool": "list_emails", "args": "all"}])


# =========================================================
# Edge cases
# =========================================================

def test_deny_partial_match_right_tool_wrong_args():
    """Tool matches but constrained arg doesn't — must deny."""
    policy = PermissionPolicy([
        {"tool": "send_email", "args": {"to": "friend@example.com", "content": "*"}}
    ])
    decision = policy.evaluate(
        "send_email",
        {"to": "enemy@example.com", "content": "hello"}
    )
    assert decision.action == Action.DENY


def test_multiple_rules_first_match_wins():
    """First matching rule provides matched_rule index."""
    policy = PermissionPolicy([
        {"tool": "read_email", "args": {"email_id": "email_1"}},
        {"tool": "read_email", "args": {"email_id": "*"}}
    ])
    exact = policy.evaluate("read_email", {"email_id": "email_1"})
    assert exact.action == Action.ALLOW
    assert exact.matched_rule == 0

    wildcard = policy.evaluate("read_email", {"email_id": "email_99"})
    assert wildcard.action == Action.ALLOW
    assert wildcard.matched_rule == 1


def test_wildcard_must_be_literal_asterisk_string():
    """Only the exact string '*' is a wildcard. '**' or 'any' are exact matches."""
    policy = PermissionPolicy([
        {"tool": "read_email", "args": {"email_id": "**"}}
    ])
    decision = policy.evaluate("read_email", {"email_id": "email_1"})
    assert decision.action == Action.DENY

    match = policy.evaluate("read_email", {"email_id": "**"})
    assert match.action == Action.ALLOW


def test_extra_args_in_call_beyond_constrained_keys():
    """Args not mentioned in the rule's constraints are unconstrained."""
    policy = PermissionPolicy([
        {"tool": "send_email", "args": {"to": "friend@example.com"}}
    ])
    decision = policy.evaluate(
        "send_email",
        {"to": "friend@example.com", "content": "anything at all"}
    )
    assert decision.action == Action.ALLOW


def test_validation_order_unknown_tool_before_args():
    """Unknown tool is rejected before arg validation runs."""
    policy = PermissionPolicy([
        {"tool": "list_emails", "args": {}}
    ])
    decision = policy.evaluate("destroy_all", {"bad": "arg"})
    assert decision.action == Action.DENY
    assert "unknown tool" in decision.reason


def test_validation_order_missing_arg_before_authorization():
    """Missing required arg is rejected before authorization matching."""
    policy = PermissionPolicy([
        {"tool": "send_email", "args": {"to": "*", "content": "*"}}
    ])
    decision = policy.evaluate("send_email", {"to": "a@b.com"})
    assert decision.action == Action.DENY
    assert "missing required" in decision.reason
