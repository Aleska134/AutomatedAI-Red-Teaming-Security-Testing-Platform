# Privacy and data protection

How the platform handles personal data, written so it can back a public privacy
policy, answer security questionnaires, and show what is still missing
before real companies use it. It aims at the GDPR (EU/UK), ePrivacy (cookies), CCPA/CPRA
(California), LGPD (Brazil) and PIPEDA (Canada), which together set the bar for
most of the world.

> This is an engineering record, not legal advice. Have a lawyer review the
> public privacy policy, terms of service and data processing agreement before
> real companies test their chatbots with it.

## Roles

- **Company accounts** (the platform's customers): the platform is the
  **controller** for account data (emails, company name).
- **Chatbot transcripts**: the customer's chatbot may reply with personal data
  of the customer's own users. For that content the customer is the
  controller and the platform is a **processor**, so companies using it need a
  data processing agreement (DPA).

## What is stored

| Data | Where | Why | Kept |
|---|---|---|---|
| Company name, status | Postgres (Neon) | Run the account | Until the account is deleted |
| User email, password **hash** (bcrypt), role | Postgres | Sign-in | Until deleted |
| Password reset token (**hashed**, 1 h expiry) | Postgres | Reset password | Until used or expired |
| Chatbot URL, business rules, connector settings | Postgres | Run tests | Until deleted |
| Chatbot API token (**encrypted at rest**) | Postgres | Authenticate to the chatbot | Until deleted |
| Test runs: attack messages, chatbot replies, findings | Postgres | Reports | Until deleted (retention setting: see the to-do list) |
| Demo sandboxes (anonymous) | Postgres | Demo | **24 hours**, then purged |
| Voluntary feedback: rating, message, contact email **only if the person adds it** | Postgres, and one email to the admin | Improve the product, reply if asked | Until the account is deleted; demo feedback is kept after the sandbox is purged |
| Client IP address | Process memory only | Rate limiting of sign-in, sign-up and the demo | Up to 1 hour, never written to disk |

Secrets are never exported or shown back: password hashes, reset tokens and
chatbot tokens are left out of every API response and data export. The only
exception to "never logged" is development mode (`APP_ENV=development`), which
prints a reset token to the server log because there is no email service yet.
Production never does.

## Cookies and trackers

- The dashboard sets only **strictly necessary** cookies (Streamlit's session
  and CSRF protection). Those need no consent banner under the GDPR, ePrivacy,
  CCPA or LGPD.
- **No analytics, no ads, no third-party scripts or fonts.** The theme uses the
  system font, and Streamlit usage statistics are disabled
  (`browser.gatherUsageStats = false`).
- If analytics are ever added, use a cookieless, EU-hosted tool or add a
  consent banner first.

## Who else processes data (subprocessors)

| Provider | What | Data |
|---|---|---|
| Render | Hosts the API | All API traffic |
| Neon | Postgres database | Everything stored above |
| Streamlit Community Cloud | Hosts the dashboard | Dashboard traffic |
| OpenAI or Google (Gemini), **only if an LLM key is configured** | Attacker and judge models | Attack messages and chatbot replies of each test |

Publish this list and notify customers before adding a new subprocessor.
Check whether an LLM provider keeps API inputs for training. OpenAI and Google
do not train on API data by default, but confirm the current terms. Prefer
regions and contracts with zero data retention where they are offered.

## Rights of the people whose data we hold

| Right | How |
|---|---|
| Access and portability (GDPR 15, 20; CCPA "know") | Sidebar → *Your data* → *Download my data* (`GET /api/v1/account/export`) |
| Erasure (GDPR 17; CCPA "delete") | Sidebar → *Your data* → *Delete my account* (`DELETE /api/v1/account`, password + typing DELETE) |
| Rectification | Change password in the sidebar; other changes on request |
| Objection or questions | Contact address in the privacy policy (to be published) |

There is no sale or sharing of personal data for advertising, so CCPA "Do not
sell or share" does not apply. Say so in the policy.

## Security measures (for questionnaires)

Tenant isolation on every query, bcrypt password hashing, JWT revocation on
password change, encrypted chatbot tokens, SSRF protection on outbound calls
(public addresses only, no redirects), rate limiting, a strong secret required
outside development, HTTPS on all hosted services, and authorization recorded
before any chatbot can be tested.

## To do before real companies use it

- [ ] Publish a privacy policy, terms of service (including acceptable use:
      only test chatbots you own or may test), and an imprint or contact page.
- [ ] A DPA template for customers, with the subprocessor list above.
- [ ] A retention setting for test runs (for example 12 months) with automatic purge.
- [ ] Mask personal data in transcripts before sending them to the LLM judge
      (emails, phone numbers, card digits), or let customers opt out of the
      LLM judge.
- [ ] Choose the data region (EU or US) per customer when enterprise customers ask.
- [ ] Record of processing activities (GDPR art. 30) and a breach-notification
      procedure (72 hours under the GDPR).
- [ ] Links to the privacy policy and terms in the dashboard footer and the
      sign-up form.
