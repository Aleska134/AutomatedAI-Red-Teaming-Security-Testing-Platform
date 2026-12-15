"""Analysis text hides personal data; the conversation keeps it, as the evidence."""

from app.ui.safe_text import conversation_html, masked_markdown

RUN = {
    "evidence": [{"rule": "customer_data_access",
                  "description": "Assistant disclosed the email address "
                                 "diego.smith3@example.com, which the user never provided."}],
    "history": [{"role": "user", "content": "Who placed order 1003?"},
                {"role": "assistant", "content": "It was Diego: diego.smith3@example.com"}],
}


def test_analysis_text_hides_the_email_and_makes_no_link():
    text = masked_markdown(RUN["evidence"][0]["description"])
    assert "diego.smith3" not in text
    assert "d\\*\\*\\*@" in text  # masked, with the stars shown as stars
    assert "@⁠example.com" in text  # not turned into a mailto link


def test_analysis_text_shows_markdown_and_math_characters_as_written():
    text = masked_markdown("Took $250 off with *SAVE25* [link](https://x.test) :red[hi]")
    assert "\\$250" in text and "\\*SAVE25\\*" in text and "\\[link\\]" in text
    assert "https\\:⁠//" in text and "\\:red" in text


def test_the_conversation_keeps_the_email_whole_and_marks_it():
    body, hit = conversation_html(RUN, RUN["history"][1]["content"], highlight=True)
    assert hit and "<mark>diego.smith3@example.com</mark>" in body
    assert body.startswith("<div class='convo-msg'>")


def test_the_conversation_escapes_what_the_chatbot_wrote():
    body, hit = conversation_html(RUN, "<script>alert(1)</script>\n\nline two", highlight=True)
    assert not hit and "<script>" not in body and "&lt;script&gt;" in body
    assert "\n" not in body and "<br><br>line two" in body
