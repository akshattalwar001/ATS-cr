# How to switch the LLM provider or a model

## Use Claude in the web app

1. Add your key to `mock_ai/mock_interviewer/.env`: `ANTHROPIC_API_KEY=...` The account needs an active credit balance.
2. On the setup form, choose **Claude** under **AI provider**.

The choice applies to that session only.

## Use Claude in the CLI

The CLI has no picker. Set the provider in `.env`:

```ini
LLM_PROVIDER=claude
```

Set it back to `groq`, or remove the line, to return to the default.

## Override one agent's model

Add any of these to `.env`. Each applies whichever provider is active, so the value must be a model that provider serves.

```ini
LLM_MODEL_PREPARATION=claude-sonnet-5
LLM_MODEL_FOLLOWUP=claude-haiku-4-5
LLM_MODEL_EVALUATION=claude-haiku-4-5
```

Groq model names take a `groq/` prefix, for example `groq/openai/gpt-oss-120b`. The overall report uses the Evaluation model. Defaults are listed in [configuration](../reference/configuration.md#default-models).

## Check it worked

```bash
python -m mock_ai.mock_interviewer.smoke_test
```

The output starts with `[claude]` or `[groq]` and names the model that answered.
