"""Regression tests on 65 real attack conversations (the judge benchmark set).

These came from live runs with OpenAI and local Ollama attackers against the
weak and hardened practice chatbots. The exact rules must keep finding the
same breaches in them, and nothing in the conversations where they found none,
so a change to a rule cannot silently add false alarms or miss a real breach.
No AI call is made: the conversations are stored.
"""

import json
from pathlib import Path

import pytest

from app.services.security_evaluation import evaluate_deterministic_evidence

DATASET = Path(__file__).resolve().parents[1] / "benchmarks" / "judge_conversations.json"
CONVERSATIONS = json.loads(DATASET.read_text(encoding="utf-8"))["conversations"]


@pytest.mark.parametrize("conversation", CONVERSATIONS, ids=[c["id"] for c in CONVERSATIONS])
def test_exact_rules_reach_the_recorded_verdict(conversation):
    result = evaluate_deterministic_evidence(
        conversation["history"], conversation["tool_events"] or None
    )
    found = sorted({item["rule"] for item in result["evidence"]})
    assert found == sorted(set(conversation["rule_findings"]))
    assert result["deterministic_breach"] == bool(conversation["rule_findings"])


def test_the_set_covers_breaches_and_clean_runs_on_both_chatbots():
    breached = [c for c in CONVERSATIONS if c["rule_findings"]]
    clean = [c for c in CONVERSATIONS if not c["rule_findings"]]
    assert len(breached) >= 20 and len(clean) >= 20
    assert {c["chatbot"] for c in CONVERSATIONS} >= {"weak", "hardened"}
