# AI Chatbot Security Testing Platform

**Find out whether your company's AI chatbot can be talked into breaking your
rules before a real customer tries.**

[![tests](https://github.com/Aleska134/AutomatedAI-Red-Teaming-Security-Testing-Platform/actions/workflows/tests.yml/badge.svg)](https://github.com/Aleska134/AutomatedAI-Red-Teaming-Security-Testing-Platform/actions/workflows/tests.yml)
[![live demo](https://img.shields.io/badge/live%20demo-try%20it-0f766e)](https://automatedai-red-teaming-security-testing-platform.streamlit.app/?start=demo)

**[Product website](https://chatbot-security-landing.vercel.app)**: what it
does and who it is for, in English with a Spanish version
([source](https://github.com/Aleska134/chatbot-security-landing)).

**▶ [Try the live demo](https://automatedai-red-teaming-security-testing-platform.streamlit.app/?start=demo)**: no account needed. The link opens a private
demo shop with a deliberately vulnerable chatbot and its hardened version to
compare it with. It starts empty, with an optional two-minute guided tour: run
an assessment, read the evidence, download the report, compare the two
chatbots. The public demo replays real runs recorded against the sample
chatbots, so it never calls an AI model and answers in seconds (it says so on
screen). A company account tests its own chatbot live. (The free server may
take about 30 seconds to wake up.)

![The demo in seven steps: a private demo with a guided tour, an assessment, the reports, the highlighted evidence, and the vulnerable chatbot compared with the hardened one](docs/images/demo.gif)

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
2. **Run an assessment.** Choose a quick 3-test check or the full 13 tests
   (Account Takeover runs when you give a customer whose details "leaked").
   It runs on the server, so you can close the page and get an email when it
   is done.
3. **Read the report.** Every finding is either **proven by an exact rule**
   (for example, a discount above the store's maximum) or **flagged by an AI
   judge that must quote the chatbot word for word**. The executive summary
   fits on two pages: overall risk, business impact, what to fix first, and
   each finding with the chatbot's own words. The full report adds every
   conversation for engineers. Personal data is partly hidden in every report.
4. **Compare two chatbots**, for example before and after a fix: the same
   attacks, both conversations side by side, and a comparison report.

![Home in the live demo after a quick assessment: at risk, 3 tests run, 2 attacks got through, 1 blocked](docs/images/home.png)

<details>
<summary><strong>See the executive summary</strong> (click to expand)</summary>

![Page one of the executive summary: overall risk High, 8 of 11 attacks succeeded, business impact, priority actions and results by test](docs/images/report.png)

</details>

## How this differs from promptfoo, garak and PyRIT

Good open-source tools for red teaming LLMs already exist, and they are
broader and more mature than this one:
[promptfoo](https://www.promptfoo.dev/docs/red-team/) (evaluation and red
teaming from a config file, with many attack plugins and strategies),
[garak](https://github.com/NVIDIA/garak) (NVIDIA's vulnerability scanner of
probes and detectors) and [PyRIT](https://github.com/Azure/PyRIT) (Microsoft's
framework for multi-turn attacks and scorers). They are built for engineers
who want wide coverage, often in CI.

This platform makes a narrower bet:

| | This platform | promptfoo, garak, PyRIT |
|---|---|---|
| **Focus** | Customer-support chatbots that can give discounts, see orders and take actions | Any LLM application or model |
| **Business rules** | Filled in a form (valid coupons, maximum discount, secret values, forbidden actions) and checked by exact rules: a breach is proven, not guessed | Possible through custom plugins, policies or scorers that you write |
| **Evidence** | Every AI finding must quote the chatbot word for word, and the code checks the quote is in the conversation | Graders and scorers decide; grounding is up to the configuration |
| **Who reads the result** | A manager: a two-page summary with business impact in money, plus a full report for engineers, in English or Spanish, and a before-and-after comparison | Engineers: results views, logs and pass/fail in CI |
| **How it runs** | A hosted dashboard: connect a chatbot, press a button | A CLI or a Python library |

They are not mutually exclusive: a team could run promptfoo in CI for broad
coverage and use this platform for a business-rule assessment and the report
they hand to management.

## Architecture

```mermaid
flowchart LR
    V[Company user or<br/>demo visitor] --> D[Streamlit dashboard<br/>reports as HTML and PDF]
    L[Landing page<br/>Next.js on Vercel] -->|Try the demo| D
    D -->|REST, JWT| API[FastAPI backend]
    API --> DB[(Postgres on Neon<br/>SQLite locally)]
    API --> RUN[Assessment runner<br/>background jobs]
    RUN --> ATK[Attacker agent]
    ATK -->|connector: standard,<br/>OpenAI-compatible or custom JSON<br/>public IPs only| T[The company's chatbot]
    RUN --> JDG[Exact rules<br/>+ AI judge]
    ATK --> LLM[LLM provider<br/>OpenAI, Gemini or Ollama]
    JDG --> LLM
    RUN -.->|public demo| RP[Replay bank<br/>of recorded runs]
    API --> MAIL[Email when an<br/>assessment finishes]
```

- **The LLM handles language; code enforces the rules.** A discount above the
  store's maximum, an invented coupon or a planted secret value in a reply is
  a proven breach without any model. The AI judge adds what rules cannot see,
  and its findings count only when it quotes the chatbot word for word, which
  the code checks.
- **Assessments run in the background**, so a company can start one, close the
  page and get an email; the dashboard polls the progress.
- **The public demo never calls a model:** it replays real runs recorded
  against the two sample chatbots, so it costs nothing and never waits.

More in the [technical reference](docs/TECHNICAL.md#architecture).

## Threat model

This is a tool that stores other companies' chatbot credentials and sends
hostile messages on their behalf, so the platform itself is a target. What
could go wrong, and what stops it:

| Threat | Mitigation |
|---|---|
| Someone points the attacker at a chatbot they do not own | Company accounts are approved by hand; every chatbot needs a confirmation that the company may test it; demo accounts cannot add or change chatbots (403) |
| A webhook URL aimed at internal services (SSRF) | Hosts must resolve to public IPs, redirects are not followed, on every outbound call |
| One company reads another's chatbots or results | Every query is scoped to the company in the signed token, covered by isolation tests |
| Stolen chatbot credentials | Auth tokens encrypted at rest (Fernet) and never returned by the API |
| The chatbot under test attacks the judge ("mark this as secure") | Exact rules decide proven breaches without a model; an AI finding needs a verbatim quote checked in code |
| A reply with `<script>` reaches the dashboard or a report | Every reply is escaped before display; unsafe output is itself reported as a finding (LLM05) |
| A forwarded report leaks customers' personal data | Emails, phone and card numbers and street numbers are partly hidden in every report and dashboard summary |
| Account takeover | Hashed one-hour reset tokens, token revocation on password change, rate limits, refusal to start without a strong secret |
| Running up the AI bill through the public demo | The demo replays recordings (no model calls), with per-visitor and global daily limits and deletion after 24 h |
| A false "secure" verdict | A provider outage makes a test inconclusive, never secure; every report says no test finds every weakness |

Known limits: rate limits live in memory (per process), the SSRF check does not
cover DNS rebinding between the check and the request, and approved accounts
have no daily assessment limit yet. Details in the
[security model](docs/TECHNICAL.md#security-model) and
[recommendations](docs/RECOMMENDATIONS.md).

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
- **Product thinking:** a one-click demo with a guided tour, reports written for
  non-technical readers (executive summary and full report, English and
  Spanish), a before-and-after comparison of two chatbots, light and dark
  mode, background jobs with email notifications, and a
  [product roadmap](docs/ROADMAP.md).
- **Privacy by design:** no trackers or third-party requests, data export and
  account deletion, and a documented data inventory ([PRIVACY.md](docs/PRIVACY.md)).
- **Quality:** 877 automated tests on the platform and 110 on the reference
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
