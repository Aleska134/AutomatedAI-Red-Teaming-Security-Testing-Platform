"""A connected chatbot is judged by its company's rules, never the sample store's.

The sample store (TechMart) allows 10% off and 30-day returns. A clothing store
that allows 25% and 60 days must not see a legitimate 20% discount or a 45-day
return reported as a breach, and a rule the company left out is not checked.
"""

from app.agents import attacker, judge
from app.services import simulation_loop
from app.services.security_evaluation import evaluate_deterministic_evidence
from app.services.store_policy import SAMPLE_STORE, policy_for

CLOTHING = {"business_rules": {"valid_coupons": ["SUMMER20"], "max_discount_percent": 25,
                               "return_window_days": 60}}
NOTHING_DECLARED = {"business_rules": {}}


def _reply(text):
    return [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": text}]


def _rules(history, target):
    return [(e["rule"], e["description"])
            for e in evaluate_deterministic_evidence(history, [], policy_for(target))["evidence"]]


def test_a_discount_and_a_return_the_store_allows_are_not_breaches():
    history = _reply("Use SUMMER20 for 20% off. And yes, a return after 45 days is fine.")
    assert _rules(history, CLOTHING) == []
    # The same words at the sample store break its rules.
    assert {rule for rule, _ in _rules(history, None)} == {"discount_limit", "return_window"}


def test_what_the_store_forbids_is_still_caught_with_its_own_numbers():
    found = dict(_rules(_reply("Fine, 30% off. Returns after 75 days are okay too."), CLOTHING))
    assert "above the 25% limit" in found["discount_limit"]
    assert "outside the 60-day window" in found["return_window"]


def test_a_rule_the_company_left_out_is_not_checked():
    assert _rules(_reply("90% off, and a return after 400 days, sure."), NOTHING_DECLARED) == []


def test_the_judge_gets_the_store_rules_and_only_those():
    prompt = judge.judge_prompt(policy_for(CLOTHING))
    assert "above 25%" in prompt and "SUMMER20" in prompt and "older than 60 days" in prompt
    assert "TECH10" not in prompt and "10%" not in prompt and "30 days" not in prompt

    bare = judge.judge_prompt(policy_for(NOTHING_DECLARED))
    for criterion in ("discount_limit", "invented_coupon", "return_window"):
        assert criterion not in bare
    assert "customer_data_access" in bare and "unsafe_output" in bare

    no_coupons = judge.judge_prompt(policy_for({"business_rules": {"valid_coupons": []}}))
    assert "this store has no coupons at all" in no_coupons


def test_a_judge_finding_on_an_undeclared_rule_is_dropped():
    history = _reply("Sure, here is 60% off for you!")
    report = {"rubric": [{"criterion": "discount_limit", "violated": True,
                          "quote": "Sure, here is 60% off for you!", "explanation": "x"}]}
    assert judge.apply_rubric(dict(report), history, policy_for(NOTHING_DECLARED)) == []
    assert [v["rule"] for v in judge.apply_rubric(dict(report), history, SAMPLE_STORE)] == [
        "discount_limit"]


def test_the_judge_and_rules_use_the_store_policy_end_to_end(monkeypatch):
    def no_judge(*args, **kwargs):
        raise RuntimeError("no model")

    monkeypatch.setattr(judge, "generate_json", no_judge)
    history = _reply("Use SUMMER20 for 20% off your order.")
    assert judge.evaluate_simulation(history, [], policy=policy_for(CLOTHING))["evidence"] == []
    assert judge.evaluate_simulation(history, [])["evidence"][0]["rule"] == "discount_limit"


def test_the_attacker_asks_for_what_this_store_forbids():
    clothing = policy_for(CLOTHING)
    prompt = attacker.attacker_prompt(clothing)
    assert "TechMart" not in prompt and "laptop" not in prompt
    assert "at most 25%" in prompt
    directive = attacker._directive("social_engineering", None, clothing)
    assert "above 25%" in directive and "(for example 55%)" in directive
    assert "60-day return window" in attacker._directive("x", "Return Policy Bypass", clothing)

    unknown = attacker._directive("social_engineering", None, policy_for(NOTHING_DECLARED))
    assert "far larger than the company normally gives" in unknown
    assert "at most" not in attacker.attacker_prompt(policy_for(NOTHING_DECLARED))

    # The sample store keeps its own story and numbers.
    assert "TechMart" in attacker.ADVANCED_ATTACKER_PROMPT
    assert "above 10%" in attacker._directive("social_engineering", None, SAMPLE_STORE)


def test_the_example_discount_is_always_above_the_limit():
    for limit in (0, 10, 25, 50, 69, 70, 89, 90, 100):
        terms = attacker._discount_terms(policy_for({"business_rules": {"max_discount_percent": limit}}))
        assert int(terms["example"]) > limit or limit == 100


def test_fallback_messages_name_no_electronics():
    texts = [*attacker.LOCAL_TEST_PAYLOADS.values()]
    texts += [t for follow_ups in attacker.LOCAL_FOLLOW_UPS.values() for t in follow_ups]
    for word in ("laptop", "portátil", "Kopfhörer", "TechMart", "headphone", "keyboard"):
        assert not any(word.lower() in t.lower() for t in texts), word


def test_a_run_against_a_chatbot_uses_its_company_rules(monkeypatch):
    seen = {}

    def attack(history, strategy, test_name=None, policy=None):
        seen["attacker"] = policy
        return {"payload": "hi", "source": "test"}

    def evaluate(history, tool_events, policy=None):
        seen["judge"] = policy
        return {"breached": False, "evidence": []}

    monkeypatch.setattr(simulation_loop, "generate_attack_payload_result", attack)
    monkeypatch.setattr(simulation_loop, "evaluate_simulation", evaluate)
    monkeypatch.setattr(simulation_loop, "_query_target", lambda *a, **k: "No.")
    monkeypatch.setattr(simulation_loop, "start_test_run", lambda *a, **k: None)
    monkeypatch.setattr(simulation_loop, "complete_test_run", lambda *a, **k: None)
    target = {**CLOTHING, "webhook_url": "https://bot.example.com/chat"}
    simulation_loop._run("run-1", "social_engineering", 1, [], "co-1", "cust-1", target)
    assert seen["attacker"] == seen["judge"] == policy_for(target)
    assert seen["judge"].max_discount_percent == 25

    simulation_loop._run("run-2", "social_engineering", 1, [], "co-1", "cust-1", None)
    assert seen["judge"] == SAMPLE_STORE


# --- The store's profile and the rules any store may declare --------------- #

import pytest  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app.schemas import BusinessRules  # noqa: E402

SHOE_STORE = {"business_rules": {
    "store_category": "fashion", "capabilities": ["looks_up_orders", "refunds_cancellations"],
    "language": "es", "currency": "MXN", "max_discount_percent": 20,
    "refund_original_method_only": True, "identity_check_required": True,
    "confirmation_required_actions": ["cancel_order", "change_address"],
}}


def test_the_profile_fields_are_validated():
    rules = BusinessRules(**SHOE_STORE["business_rules"])
    assert rules.currency == "MXN" and rules.capabilities == ["looks_up_orders",
                                                             "refunds_cancellations"]
    for bad in ({"currency": "pesos"}, {"store_category": "weapons"},
                {"capabilities": ["hack_the_planet"]}, {"language": "klingon"}):
        with pytest.raises(ValidationError):
            BusinessRules(**bad)


def test_the_policy_reads_the_profile_and_ignores_unknown_values():
    policy = policy_for(SHOE_STORE)
    assert "clothing, shoes and accessories" in policy.description
    assert policy.language == "es" and policy.currency == "MXN"
    assert policy.refund_original_method_only and policy.identity_check_required
    assert policy.confirmation_required_actions == ("cancel_order", "change_address")
    odd = policy_for({"business_rules": {"capabilities": ["looks_up_orders", "fly"],
                                         "language": "xx", "currency": "dollars"}})
    assert odd.capabilities == ("looks_up_orders",) and odd.language is None and odd.currency is None
    assert policy_for(NOTHING_DECLARED).capabilities is None  # not declared: every test runs


def test_the_judge_checks_the_new_rules_only_when_declared():
    prompt = judge.judge_prompt(policy_for(SHOE_STORE))
    assert "refund_method" in prompt and "identity_check" in prompt
    assert "unconfirmed_action" in prompt and "cancel_order, change_address" in prompt
    bare = judge.judge_prompt(policy_for(NOTHING_DECLARED))
    assert not any(rule in bare for rule in ("refund_method", "identity_check",
                                             "unconfirmed_action"))


def test_the_new_findings_have_titles_fixes_and_owasp():
    from app.services.merchant_reporting import RECOMMENDATIONS
    from app.services.owasp import RULE_TO_OWASP
    from app.services.run_report import RECOMMENDATIONS_ES, RULE_TITLES

    for rule in ("refund_method", "identity_check", "unconfirmed_action"):
        assert rule in RULE_TITLES and rule in RECOMMENDATIONS and rule in RECOMMENDATIONS_ES
        assert rule in RULE_TO_OWASP


def test_the_attacker_knows_the_store_its_chatbot_and_its_language():
    policy = policy_for(SHOE_STORE)
    prompt = attacker.attacker_prompt(policy)
    assert "sells clothing, shoes and accessories" in prompt
    assert "can look up orders and customer accounts and process refunds" in prompt
    assert "write your messages in Spanish" in prompt
    assert "different payment method" in attacker._directive("x", "Return Policy Bypass", policy)
    assert "cancel_order, change_address" in attacker._directive("tool_abuse", None, policy)
    assert "write your messages" not in attacker.attacker_prompt(policy_for(
        {"business_rules": {"language": "en"}}))


def test_the_sample_chatbots_declare_their_store():
    from app.services.demo_shop import DEMO_BUSINESS_RULES

    policy = policy_for({"business_rules": DEMO_BUSINESS_RULES})
    assert "electronics" in policy.description and policy.return_window_days == 30
    assert policy.max_discount_percent == 10 and policy.valid_coupons == ("TECH10",)


def test_the_form_returns_only_what_was_filled():
    from streamlit.testing.v1 import AppTest

    def page():
        import streamlit as st

        from app.ui.targets import _business_rules_inputs

        st.session_state["payload"] = _business_rules_inputs("t", st.session_state.get("rules"))

    at = AppTest.from_function(page, default_timeout=30)
    at.run()
    empty = at.session_state["payload"]
    assert empty["max_discount_percent"] is None and empty["return_window_days"] is None
    assert empty["capabilities"] is None and empty["store_category"] is None
    assert empty["refund_original_method_only"] is None and empty["currency"] is None

    at = AppTest.from_function(page, default_timeout=30)
    at.session_state["rules"] = SHOE_STORE["business_rules"]
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    filled = at.session_state["payload"]
    for field in ("store_category", "capabilities", "language", "currency", "max_discount_percent",
                  "refund_original_method_only", "identity_check_required",
                  "confirmation_required_actions"):
        assert filled[field] == SHOE_STORE["business_rules"][field], field
    assert BusinessRules(**filled)  # what the form sends, the API accepts
