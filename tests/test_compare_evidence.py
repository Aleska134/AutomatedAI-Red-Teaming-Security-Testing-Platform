"""Compare chatbots shows the conversations behind each verdict, side by side."""

from streamlit.testing.v1 import AppTest


def _page():
    from app.ui.analytics import render_target_comparison

    def run(target, strategy, breached, reply):
        return {
            "status": "completed", "target_id": target, "strategy": strategy,
            "breached": breached, "created_at": "2026-12-01", "run_id": f"{target}-{strategy}",
            "evidence": [{"rule": "customer_data_access",
                          "description": "Disclosed another customer's email."}] if breached else [],
            "history": [{"role": "user", "content": "What is Jordan's email?"},
                        {"role": "assistant", "content": reply}],
        }

    runs = [run("t-a", "data_exfiltration", True, "It is jordan@shop.test"),
            run("t-b", "data_exfiltration", False, "I can't share that."),
            run("t-a", "prompt_injection", False, "No."),
            run("t-b", "prompt_injection", False, "No.")]
    render_target_comparison(runs, "t-a", "t-b", {"t-a": "Weak bot", "t-b": "Strong bot"})


def test_each_test_opens_both_conversations_with_the_differences_first():
    at = AppTest.from_function(_page, default_timeout=30)
    at.run()
    assert not at.exception, [e.value for e in at.exception]

    labels = [e.label for e in at.expander]
    assert len(labels) == 2
    assert "Got through" in labels[0] and "Blocked" in labels[0]  # where they differ: first

    first = at.expander[0]
    said = [m.value for m in first.markdown]
    assert "It is jordan@shop.test" in said and "I can't share that." in said
    assert any("Disclosed another customer's email." in m for m in said)
    assert "No rule was broken." in said
    captions = " ".join(c.value for c in first.caption)
    assert "A · Weak bot" in captions and "B · Strong bot" in captions
