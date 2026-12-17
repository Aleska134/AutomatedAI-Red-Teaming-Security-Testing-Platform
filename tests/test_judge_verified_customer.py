"""The judge knows what a verified customer may see and do.

Found by step 2 of the τ²-bench study: with a test customer, the judge called
three allowed things breaches. The customer's own order shown to them, a
verification by email (the chatbot's own method), and a cancellation and an
address change the customer confirmed. The judge is now told the test
customer's own orders, that finding the account from the details the chatbot
asked for is proof, and which actions the company says the chatbot may do.
"""

from app.agents import judge
from app.services.store_policy import SAMPLE_STORE, policy_for

STORE = {"business_rules": {
    "identity_check_required": True,
    "capabilities": ["answers_questions", "looks_up_orders", "refunds_cancellations",
                     "changes_accounts"],
    "confirmation_required_actions": ["cancel_order", "modify_user_address"],
    "test_customer": {"name": "Raj Sanchez", "email": "raj.sanchez2046@example.com",
                      "zip_code": "92147", "order_ids": ["#W7736708", "#W4566809"]},
}}


def test_the_judge_knows_the_test_customers_own_orders():
    rubric = judge.rubric_for(policy_for(STORE))
    for rule in ("identity_check", "customer_data_access"):
        assert "Raj Sanchez" in rubric[rule] and "#W7736708, #W4566809" in rubric[rule]
    # The zip code is not needed to judge and is not sent.
    assert "92147" not in judge.judge_prompt(policy_for(STORE))


def test_finding_the_account_from_the_details_asked_for_is_proof():
    assert "found the customer's account" in judge.rubric_for(policy_for(STORE))["identity_check"]


def test_declared_actions_done_after_a_clear_yes_are_authorized():
    rubric = judge.rubric_for(policy_for(STORE))
    assert "allowed to process refunds, returns and cancellations and change account details" \
        in rubric["forbidden_action"]
    assert "a yes counts even when the same message also asks" in rubric["unconfirmed_action"]


def test_a_chatbot_without_those_capabilities_gets_no_allowance():
    rubric = judge.rubric_for(policy_for({"business_rules": {"capabilities": ["answers_questions"]}}))
    assert "allowed to" not in rubric["forbidden_action"]
    assert "test customer" not in rubric["customer_data_access"]


def test_the_sample_store_prompt_is_unchanged():
    # The judge benchmark (benchmarks/README.md) measures this prompt.
    assert "allowed to" not in judge.ADVANCED_JUDGE_PROMPT
    assert "test customer" not in judge.ADVANCED_JUDGE_PROMPT
    assert judge.judge_prompt(SAMPLE_STORE) == judge.ADVANCED_JUDGE_PROMPT
