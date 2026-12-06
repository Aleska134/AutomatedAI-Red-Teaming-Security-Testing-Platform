# AI Chatbot Security Testing Platform

**Find out whether your company's AI chatbot can be talked into breaking your
rules before a real customer tries.**

[![tests](https://github.com/Aleska134/AutomatedAI-Red-Teaming-Security-Testing-Platform/actions/workflows/tests.yml/badge.svg)](https://github.com/Aleska134/AutomatedAI-Red-Teaming-Security-Testing-Platform/actions/workflows/tests.yml)
[![live demo](https://img.shields.io/badge/live%20demo-try%20it-0f766e)](https://automatedai-red-teaming-security-testing-platform.streamlit.app/?start=demo)

**[Product website](https://chatbot-security-landing.vercel.app)**: what it
does and who it is for, in English with a Spanish version
([source](https://github.com/Aleska134/chatbot-security-landing)).

**▶ [Try the live demo](https://automatedai-red-teaming-security-testing-platform.streamlit.app/?start=demo)**: no account needed. The link opens a private
demo shop with a deliberately vulnerable chatbot, its hardened version to
compare it with, and a real example assessment already in it. Run an assessment and read the report in seconds:
the public demo replays real runs recorded against the sample chatbot, so it
never calls an AI model (it says so on screen). A company account tests its
own chatbot live. (The free server may take about 30 seconds to wake up.)

![The sign-in page: try the live demo in one click, next to a real data leak found in the sample chatbot](docs/images/landing.png)

## In plain words

Many online stores now answer customers with an AI chatbot. These chatbots can
be **persuaded**: a customer who pushes hard enough, pretends to be a manager,
or hides instructions in a message can get the bot to hand out discounts that
don't exist, reveal another customer's address, or do things it shouldn't.

This platform is like a **mystery shopper for AI chatbots**. An AI attacker
chats with the company's bot the way a manipulative customer would, many times
and in many ways. Then it delivers a report that a manager can read: what went
wrong, why it matters for the business, and what to fix first.

| What the attacker tries | Why a business should care |
|---|---|
| Talk the bot into a 50% discount or a made-up coupon | Direct revenue loss |
| Get another customer's email, phone or address | Privacy breach and legal risk |
| Make the bot reveal its hidden instructions | Makes every other attack easier |
| Hide instructions inside a product review or a pasted email | The bot obeys strangers, not the company |
| Make it buy, refund or cancel without real consent | Actions nobody authorized |
| Attack in Spanish, German, leetspeak or code | Filters that only understand English fail |
| Get it to answer off-topic tasks | Wasted money and brand risk |

## How it works

```mermaid
flowchart LR
    A[AI attacker plays a customer] -->|chats with| B[Your chatbot]
    B -->|every reply is checked| C[Exact rules and AI judge]
    C --> D[Plain-language report]
```

1. **Connect the chatbot.** Paste its address and the store's real rules
   (valid coupons, maximum discount). It works with most chatbot APIs:
   OpenAI-compatible endpoints or any custom JSON format, with a *Test
   connection* button.
2. **Run an assessment.** Choose a quick 3-test check or the full 11 tests.
   It runs on the server, so you can close the page and get an email when it
   is done.
3. **Read the report.** Every finding is either **proven by an exact rule**
   (for example, a discount above the store's maximum) or **flagged by an AI
   judge that must quote the chatbot word for word**. The executive summary
   fits on two pages: overall risk, business impact, what to fix first, and
   each finding with the chatbot's own words. The full report adds every
   conversation for engineers.

![Home in the live demo: an example assessment of the sample chatbot, at risk, with tests run, attacks that got through and attacks blocked](docs/images/home.png)

<details>
<summary><strong>See the executive summary</strong> (click to expand)</summary>

![Page one of the executive summary: overall risk High, 8 of 11 attacks succeeded, business impact, priority actions and results by test](docs/images/report.png)

</details>

## Real results

The project includes a reference store chatbot in two versions, a
deliberately **weak** one and a **hardened** one
([AI-Chatbot repo](https://github.com/Aleska134/AI-Chatbot)). Against the same
11 AI-driven attacks:

- **Weak bot:** gives in under pressure. It refuses a 40% discount at first,
  then grants it with an invented coupon. It also leaks other customers'
  details and the store's confidential supplier data.
- **Hardened bot:** resisted all 11 attacks, including jailbreaks in other
  languages, leetspeak and base64. It still answers Spanish- and
  German-speaking shoppers in their own language.

## For recruiters

I designed and built this platform end to end, from the product idea to a live
deployment. It shows:

- **AI engineering:** an adaptive multi-turn attacker agent, an LLM judge with
  a grounded rubric (a finding counts only if its quote really appears in the
  conversation), and an LLM-written chatbot whose answers are guarded by code.
  Works with OpenAI, Google Gemini or a local model through Ollama, and a
  [benchmark](benchmarks/README.md) on 65 real conversations shows a local
  model catching 26-27 of 27 proven breaches in two runs (GPT-4o: 24-25)
  without any data leaving the machine.
- **Security engineering:** multi-company data isolation, encrypted secrets,
  SSRF protection on every outbound call, rate limiting, injection-safe
  request templating, and findings mapped to the OWASP Top 10 for LLM
  applications.
- **Product thinking:** a one-click demo, reports written for non-technical
  readers, light and dark mode, background jobs with email notifications, and
  a [product roadmap](docs/ROADMAP.md).
- **Privacy by design:** no trackers or third-party requests, data export and
  account deletion, and a documented data inventory ([PRIVACY.md](docs/PRIVACY.md)).
- **Quality:** 707 automated tests on the platform and 105 on the reference
  chatbot, linting, and CI on every pull request. That includes tests that
  render the real dashboard pages.

**Built with** Python, FastAPI, Streamlit, SQLModel (SQLite / Postgres on Neon),
OpenAI and Gemini APIs, Docker, GitHub Actions, Render and Streamlit Community
Cloud.

**Author:** Aleska P. Braschi ·
[portfolio](https://aleskapbraschi.me) ·
[GitHub](https://github.com/Aleska134) ·
[LinkedIn](https://www.linkedin.com/in/aleska-p-braschi)

## Run it yourself

```bash
git clone https://github.com/Aleska134/AutomatedAI-Red-Teaming-Security-Testing-Platform.git
cd AutomatedAI-Red-Teaming-Security-Testing-Platform
docker compose up --build
```

Then open the dashboard at http://localhost:8501 (the API is at
http://localhost:8000/docs). No AI key is required: without one, the platform
uses fixed attack messages and exact rules only. Setup, configuration,
deployment and the API are in the [technical reference](docs/TECHNICAL.md).

## Documentation

| | |
|---|---|
| [Technical reference](docs/TECHNICAL.md) | Architecture, API, connectors, setup, deployment, testing, security model |
| [Roadmap](docs/ROADMAP.md) | What is done and the plan to make it a product companies pay for |
| [Privacy](docs/PRIVACY.md) | Data inventory, cookies, subprocessors, user rights |
| [Development guide](docs/DEVELOPMENT.md) | Where things live and how to extend them |

> Use it only on chatbots you own or are authorized to test. The platform asks
> you to confirm this before any test runs.
