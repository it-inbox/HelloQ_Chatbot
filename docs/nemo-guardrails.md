# NeMo Guardrails (optional extra checks)

NVIDIA NeMo Guardrails is added as one extra layer **after** our own rules (`docs/guardrails.md`).
It does not replace them: the cheap rules still run first and still produce the fixed replies.

Docs used (latest stable when written: v0.24.1): [Checking messages](https://docs.nvidia.com/nemo/guardrails/run-guardrailed-inference/using-python-apis/check-messages),
[LLM self-check](https://docs.nvidia.com/nemo/guardrails/configure-guardrails/guardrail-catalog/self-check),
[Model configuration](https://docs.nvidia.com/nemo/guardrails/configure-guardrails/yaml-schema/model-configuration).

## What it checks
| Rail | When | Question it asks the model |
|---|---|---|
| `self check input` | after our rules passed, before search | should this message be blocked? (jailbreaks, asking for rules or other users' data, harmful requests) |
| `self check output` | after our output checks, before the visitor sees the answer | should this answer be blocked? (leaks the rules, promises refunds, certain claims about encryption or location, legal or medical advice, asks for OTPs) |

The policy text is in `app/guardrails/nemo_prompts.yml`. Edit it to tune what is blocked.
The model is a Groq model reached through Groq's OpenAI-compatible endpoint (`engine: openai` with a `base_url`), so no new provider or LangChain is needed.

## Modes (`NEMO_MODE`)
| Mode | Effect on visitors |
|---|---|
| `off` | nothing runs |
| `log` (default) | checks run in the background; each result is logged as `NeMo input rail (log only): WOULD BLOCK ...`. Nothing is blocked and nobody waits |
| `enforce` | the reply waits for the check (up to `NEMO_TIMEOUT_SECONDS`) and a block is honoured: input blocked → the usual "I can only help with questions about this service" reply, outcome `blocked`; output blocked → a short "contact support" reply, outcome `blocked` |

Recommended path: run in `log` for a few days, read the log lines against the real conversations, then switch to `enforce`.
Blocked outcomes count towards the abuse lock (5 strikes in 10 minutes), like our own injection blocks.

## Cost and speed
Each rail is one extra LLM call to Groq. In `enforce` mode with both rails on, an answered message makes **two more Groq calls in sequence with the answer call**. Set `NEMO_MODEL` to a small, fast, non-reasoning Groq model (see the Groq console for current model ids) to keep this short. With a reasoning model such as the default chat model, NeMo's docs warn that the verdict needs enough `max_tokens`; a small instant model avoids the problem.
Use `NEMO_INPUT_RAIL` / `NEMO_OUTPUT_RAIL` to run only one of the two.

## Fails open
If `nemoguardrails` is not installed, the model is unreachable or a check times out, the message goes through (our own rules already ran) and one line is logged. The app never fails because of NeMo.

## Install
`pip install -r requirements-nemo.txt` (pinned `>=0.24,<0.25`). The Dockerfile installs it by default; build with `--build-arg INSTALL_NEMO=false` to leave it out.
Keep the Groq key in the environment (`GROQ_API_KEY`); the code passes it to NeMo through an in-process environment variable, never through a file.
