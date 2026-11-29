# Roadmap

Strategy: **secure → credible → sellable.** No new features until the platform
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
- [x] Plain-language report for non-technical readers (bottom line, business
      impact, what to fix first, highlighted evidence) and a modern dashboard
      with light and dark mode.
- [ ] Landing page explaining the product, with the dashboard and landing
      translatable (English / Spanish) through one i18n layer.
- [ ] README: demo GIF, architecture diagram, threat model section.
- [ ] Short write-up: "I built a tool that attacks AI chatbots — here's what I found."

## Phase 5 — Usable by any company (adoption blockers)

Positioning: *a penetration test for AI support agents. We find the ways
customers can talk your bot into giving away money or data, before someone
does.* The edge is business-rule testing (discounts, coupons, data, actions)
with exact evidence and reports a manager understands.

- [x] **Universal connector:** standard, OpenAI-compatible and custom JSON
      APIs, session-keeping bots, any auth header, and a *Test connection* button.
- [ ] Background assessments: start, close the tab, get an email or Slack
      message when the report is ready (the page no longer blocks).
- [ ] Always-on hosting (paid Render instance or a keep-warm ping) so the
      first impression never waits 60 s.
- [ ] Platform connectors: Intercom, Zendesk, Botpress, Voiceflow, and
      testing a website chat widget directly.

## Phase 6 — Why companies pay (and keep paying)

- [ ] **Re-test a finding** with one click, and compare two assessments
      ("this release is worse than the last one").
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
- [ ] Reproducibility: store attacker and judge model and version per run.
- [ ] "Not an issue" feedback on findings that tunes severity and the judge.
- [ ] Teams and roles, SSO (Google, Microsoft), audit log.
- [ ] Cost controls: token budget per assessment, model choice, bring your own key.
- [ ] Privacy: see [PRIVACY.md](PRIVACY.md). Data export and account deletion
      are done; policy pages, DPA, run retention and PII masking come next.

## Phase 8 — Commercialization

- [ ] Validate demand first: talk to 5–10 companies that ship support chatbots.
- [ ] Free scan on the landing page as a lead magnet (paste your chatbot URL,
      get a 3-attack report).
- [ ] Plans and Stripe billing (per assessment and monthly monitoring).
- [ ] Case study: the weak vs hardened reference chatbot.
