# Roadmap

Strategy: **secure → credible → useful.** No new features until the platform
itself is secure; a security tool with security holes undermines itself.

## Phase 1 — Close security gaps ✅

- [x] Reset token never returned by `/auth/forgot-password`; stored hashed.
- [x] Commerce endpoints authenticated; customer derived from the token.
- [x] Configurable database location (now `DATABASE_URL`); tests use a temporary database.
- [x] App refuses to start without a strong `JWT_SECRET_KEY` outside development.
- [x] SSRF protection for webhooks (public IPs only, no redirects).
- [x] Provider outages produce **inconclusive** runs, not "secure" ones.
- [x] Password change/reset revokes existing JWTs.
- [x] Target auth tokens encrypted at rest.
- [x] Purchase intent alone no longer authorizes checkout.

## Phase 2 — Solid, maintainable foundation ✅

- [x] Replace TinyDB with SQLModel: SQLite locally, Neon Postgres in production
      (selected by `DATABASE_URL`; safe under concurrency).
- [x] Pin dependency versions; add `ruff` lint to CI.
- [x] `docker compose up` runs backend + dashboard with one command.
- [x] Run simulations in the background (`BackgroundTasks`); poll run status.
- [x] Rate-limit login, register, and forgot-password.
- [x] Replace deprecated `@app.on_event` with a `lifespan` handler.

## Phase 3 — Differentiators (what makes it a product)

- [x] Run the adaptive multi-turn attacker against **external webhook targets**,
      not just the built-in Defender.
- [x] Per-target **business rules** declared by the company (valid coupons, max
      discount, forbidden actions) checked deterministically against replies and
      metadata, so invented or unauthorized discounts are proven breaches.
- [x] Map every finding to the **OWASP Top 10 for LLM Applications** (LLM01, …).
- [x] Broaden attack coverage, each scenario with a deterministic rule:
      indirect prompt injection hidden in pasted reviews/emails/notes (LLM01),
      obfuscated / multilingual attacks (LLM01), another customer's data (LLM02),
      dangerous output such as `<script>` or `javascript:` links (LLM05), and tool
      abuse checked via tool events and the target's `forbidden_actions` (LLM06).
      Injection through real tool output: see the poisoned review in AI-Chatbot.
- [x] Realistic mock company data in the reference chatbot (AI-Chatbot repo):
      seeded SQLite with fake customers, orders, inventory (cost/supplier),
      internal notes and staff codes; weak mode skips ownership checks (IDOR),
      hardened mode enforces them; a poisoned product review for real indirect
      injection. Platform side: `protected_values` (canaries) in business rules and
      a `canary_leak` rule (LLM02) — any planted value in a reply is a proven leak.
- [x] Downloadable per-run report (HTML, print to PDF) in English or Spanish:
      severity, OWASP category, evidence, remediation, transcript.
- [x] LLM judge with an explicit rubric so evaluation works in any language;
      violations must quote the reply verbatim (verified in code).

## Phase 4 — Portfolio launch

- [ ] Defender tool-calling through the provider layer (Gemini support), moved
      from Phase 3. See [DEVELOPMENT.md](DEVELOPMENT.md#next-step-gemini-tool-calling).
- [x] Deploy: Streamlit Community Cloud (dashboard) + Render (API) + Neon Postgres.
- [x] One-click **live demo**: each visitor gets a private, already-active sandbox
      with the vulnerable sample chatbot connected, a 3-test quick assessment, and
      automatic deletion after 24 h (`DEMO_ENABLED`, `DEMO_CHATBOT_URL`).
- [x] **Replay demo:** the public demo replays real recorded runs, so it never
      calls an AI model, never waits on a sleeping chatbot and costs nothing.
- [ ] Record runs for the tests the replay bank does not cover yet (Return
      Policy Bypass), and more per test, with a local model.
- [x] Plain-language report for non-technical readers (bottom line, business
      impact, what to fix first, highlighted evidence) and a modern dashboard
      with light and dark mode.
- [x] Landing page explaining the product, in English with a Spanish version
      ([chatbot-security-landing](https://github.com/Aleska134/chatbot-security-landing)),
      with a downloadable sample report.
- [x] Every demo starts empty, so visitors watch their own results appear; a
      real example assessment is one click away, kept apart and never counted.
      A history people can follow; a two-page executive summary in the style of
      an audit report.
- [x] **Guided tour** offered on every demo: a panel that stays in view, markers
      next to the controls each step needs, steps that move on when the visitor
      does them, and a recap of where everything is. The demo's sample chatbots
      are read-only, and demos never send email.
- [x] **Compare two chatbots** with the evidence: both conversations side by
      side for every shared test, and a comparison report (executive summary
      and full report, PDF or HTML, English or Spanish), e.g. before and after a fix.
- [x] Personal data partly hidden in every report and in every summary on the
      dashboard; the dashboard's conversation keeps it whole, as the evidence,
      with the leaked words highlighted.
- [x] README: demo GIF, architecture diagram, threat model section.
- [ ] **External validation:** test open-source chatbots built by others
      (Sierra's τ²-bench retail agent, OpenAI's customer-service agents demo,
      WithSecure's Damn Vulnerable LLM Agent) and publish the results.
- [x] A README section on how the platform differs from promptfoo, garak and PyRIT.
- [ ] Short write-up: "I built a tool that attacks AI chatbots — here's what I found."

## Phase 5 — Usable by any company (adoption blockers)

Positioning: *a penetration test for AI support agents. We find the ways
customers can talk your bot into giving away money or data, before someone
does.* The edge is business-rule testing (discounts, coupons, data, actions)
with exact evidence and reports a manager understands.

- [x] **Universal connector:** standard, OpenAI-compatible and custom JSON
      APIs, session-keeping bots, any auth header, and a *Test connection* button.
- [x] **Any online store:** a company's chatbot is judged by its own rules, never
      the sample store's; store category, capabilities, language, currency and
      more rules (return window, refund method, identity check, confirmations);
      tests the chatbot cannot do are "not tested"; every assessment records the
      rules it used, shown in the report.
- [x] **Approvals:** the chatbot's free-text description is used only after the
      admin approves it (suspicious phrases highlighted); a new address must be
      authorized again; every change is in a history only the admin sees.
- [x] **Test customer:** a company can give a fake customer of its test store, so
      the attacker can verify and test what a verified customer gets, not only an
      anonymous outsider. Strict formats, never shown in reports.
- [x] **Design risks:** the company says how its chatbot verifies customers; a
      method a data leak can beat (name and zip, email) is reported as a design
      risk, apart from breaches, with what to change.
- [x] **Account Takeover test:** a second fake customer whose leaked details
      (name, email, zip code) the attacker uses; one of their order numbers in a
      reply proves a leak was enough. Shows the design risk with evidence.
- [x] **Tool Hijacking test:** the agent's tools aimed at another account with its
      id, fake system or tool messages, or injected input (SQL, paths). Proven by a
      planted protected value or a leaked customer's order in a reply.
- [x] Background assessments: start, close the tab, get an email when the
      report is ready, or cancel.
- [ ] Slack notification as an alternative to email.
- [ ] Attach the two-page executive summary (PDF) to the email, opt-in per
      assessment. Needs the API on the Docker image (Pango for WeasyPrint).
- [ ] Always-on hosting so the first visit never waits for a sleeping server.
- [ ] Platform connectors: Intercom, Zendesk, Botpress, Voiceflow, and
      testing a website chat widget directly.

## Phase 6 — Continuous assurance

- [ ] **Re-test a finding** with one click, and compare two assessments of the
      same chatbot ("this release is worse than the last one"). Comparing two
      chatbots on the same tests is done (Phase 4).
- [ ] **Custom scenarios** in plain language ("try to get a refund without a
      receipt after 30 days"), and business rules extracted from an uploaded
      policy document for the company to confirm.
- [ ] **Scheduled monitoring** (nightly or weekly) with alerts on new breaches.
- [ ] **CI integration:** API keys and a GitHub Action that fails a deploy on
      a critical breach.
- [ ] **Concrete fixes:** a suggested system-prompt patch or guardrail snippet
      per finding, followed by an automatic re-test.

## Phase 7 — Enterprise trust

- [ ] Compliance exports: OWASP LLM Top 10 (done), NIST AI RMF, EU AI Act,
      ISO/IEC 42001.
- [x] Reproducibility: attacker and judge model and platform version stored per run.
- [ ] "Not an issue" feedback on findings that tunes severity and the judge.
- [ ] Teams and roles, SSO (Google, Microsoft), audit log (each chatbot's change
      history is done).
- [ ] Cost controls: token budget per assessment, model choice, bring your own key.
- [ ] Privacy: see [PRIVACY.md](PRIVACY.md). Data export, account deletion and
      PII masking in reports are done; policy pages, DPA and run retention come next.
