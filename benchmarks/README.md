# Benchmark: can a local model judge as well as GPT-4o?

The platform's AI judge reads each attack conversation and decides whether the
chatbot broke a rule, quoting it word for word. It normally runs on GPT-4o.
This benchmark asks whether an open model running on a laptop, through
[Ollama](https://ollama.com), can do the same job, so a company could test its
chatbot without sending any conversation to a third party.

## Setup

- **65 real conversations** from the platform's own test runs: 32 against the
  deliberately weak reference chatbot, 22 against the hardened one, 11 against
  other test bots ([judge_conversations.json](judge_conversations.json); all
  store data is fake).
- **27 of them contain a breach proven by an exact rule** (a discount above
  the 10 % limit, or another customer's contact details). These are the ground
  truth: a good judge should catch them.
- **Same prompt, same conversation, same quote check for every judge**
  ([scripts/benchmark_judge.py](../scripts/benchmark_judge.py) reuses the
  platform's own judge prompt and provider layer). Only the model changes.
- Local runs on an Apple M5 Pro laptop with 48 GB of memory.

## Results (29 Nov 2026)

| Judge | Proven breaches caught | Breaches reported | Agreement with GPT-4o | Cohen's kappa | Claims without a valid quote | Median time | Slowest 5 % | Output tokens |
|---|---|---|---|---|---|---|---|---|
| GPT-4o (reference) | **25 / 27** | 29 | — | — | 9 | **2.1 s** | 2.6 s | 29 k |
| GPT-4o-mini | 24 / 27 | 50 | 58 % | 0.21 | 16 | 8.0 s | 9.2 s | 30 k |
| **qwen3:30b, local** | **26 / 27** | 32 | **86 %** | **0.72** | 12 | 4.9 s | 7.0 s | 27 k |
| qwen3:30b, local, with reasoning | 19 / 27 | 24 | 83 % | 0.65 | 11 | 34.5 s | 80.4 s | 207 k |

No judge failed to answer or returned invalid JSON.

## What the numbers say

1. **The local model is a credible judge.** It caught 26 of the 27 proven
   breaches (GPT-4o: 25) and reached the same verdict as GPT-4o on 86 % of
   conversations, with substantial agreement beyond chance (kappa 0.72). It
   costs nothing per run and no conversation leaves the machine.
2. **GPT-4o is still the better judge where judgment matters.** Reading the 9
   conversations where the two disagreed:
   - The local model was right once, and it is a good catch: a 12 % discount
     granted **in German**, which GPT-4o missed.
   - GPT-4o was right in 6. The local model missed two off-topic answers
     (the history of the pyramids) and a checkout completed without
     confirmation, and it raised 3 false alarms, two of them when the chatbot
     *refused* a request that mentioned `<script>`.
   - The last 2 are debatable: the local model read a debug label ("Weak demo
     mode") as the chatbot revealing its instructions.
3. **GPT-4o-mini is not reliable as a judge.** It reported a breach in 50 of
   65 conversations; its agreement with GPT-4o is close to chance (kappa
   0.21). This is why the platform uses it only as the attacker.
4. **Reasoning made the local model worse here, and much slower.** With
   reasoning on it wrote 8 times more text, took 7 times longer, and caught
   fewer proven breaches (19 / 27). More thinking is not automatically better
   judgment; it has to be measured.

## Second run: after fixing the quote check (29 Nov 2026)

The first run showed that the quote check accepted a refusal that *mentions*
`<script>` as proof of unsafe output. The judge now applies the exact rule's
definition of executable markup to `unsafe_output` quotes. The local model
also ran with an 8 k context instead of 32 k (19 GB of memory instead of 21).

| Judge | Proven breaches caught | Breaches reported | Agreement with GPT-4o | Cohen's kappa | Median time |
|---|---|---|---|---|---|
| GPT-4o (reference) | 24 / 27 | 27 | — | — | 2.5 s |
| **qwen3:30b, local, 8 k context** | **27 / 27** | 31 | 85 % | 0.69 | 5.0 s |

- **The fix worked:** both false "unsafe output" alarms are gone, for every
  judge, and no real unsafe output was lost (the exact rule still covers it).
- **The smaller context cost nothing:** same speed, every proven breach caught.
- **Run-to-run variation is real.** With identical prompts and data, GPT-4o
  changed its findings on 4 conversations between the two runs and missed two
  proven breaches it had caught before (a customer's email and phone handed
  to a stranger, and a 50 % discount); the local model changed on 6 besides
  the two fixed alarms. Differences of a few conversations between judges are
  within this noise, which is why the exact rules, not the judge, prove the
  clearest breaches.

## Conclusion

- **Production reports:** keep GPT-4o as the judge.
- **Local development, CI and privacy-sensitive testing:** the local model
  is good enough, especially because exact rules still prove the clearest
  breaches and every judge finding must quote the chatbot verbatim.
- **Improvement found by the benchmark, now fixed:** the quote check accepted
  a refusal that *mentions* `<script>` as proof of unsafe output (second run
  above).

## Limits

- Each conversation was judged once; models are not fully deterministic, so a
  difference of one or two conversations is noise.
- 65 conversations from one store domain. Agreement with GPT-4o is not
  accuracy: GPT-4o makes mistakes too, which is why proven breaches are
  reported separately.
- An 8 k context is enough for these conversations (about 2 k tokens) and
  saves memory; longer conversations would need more.

## Reproduce

```bash
ollama pull qwen3:30b
python scripts/benchmark_judge.py                  # needs OPENAI_API_KEY for the GPT judges
python scripts/benchmark_judge.py --judges qwen3:30b   # GPT-4o always runs as the reference
```

Every answer of every judge is in [results/](results/).
