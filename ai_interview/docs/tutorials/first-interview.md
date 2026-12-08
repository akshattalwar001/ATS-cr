# Tutorial: your first interview

In this tutorial you install the AI Mock Interviewer, run one interview in the browser, read your scored feedback and finish with a readiness report. It takes about 15 minutes.

You'll need:

- Python 3.10 or later
- A free [Groq](https://console.groq.com) API key
- A free [Tavily](https://app.tavily.com) API key

Every command runs from the repository root, the folder that contains `mock_ai/`.

## 1. Create an environment and install

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r mock_ai/mock_interviewer/requirements.txt
```

On macOS or Linux, activate with `source .venv/bin/activate` instead.

## 2. Add your keys

Copy the template and open it:

```bash
copy mock_ai\mock_interviewer\.env.example mock_ai\mock_interviewer\.env
```

Fill in two lines and leave the rest as they are:

```ini
GROQ_API_KEY=your-groq-key
TAVILY_API_KEY=your-tavily-key
```

## 3. Check the connections

```bash
python -m mock_ai.mock_interviewer.smoke_test
```

You should see a Tavily result count, a line ending in `'pong'`, and `Smoke test complete.`

## 4. Start the web app

```bash
python -m streamlit run mock_ai/mock_interviewer/app.py
```

Your browser opens the setup form.

## 5. Set up the interview

Enter a company (for example `Stripe`) and a role (`Backend Engineer`). Leave difficulty on **medium** and the provider on **Groq (free)**, then select **Start Interview**.

The status line reads "Researching the company & preparing your first question...". The system is searching the company's careers pages before it writes anything.

## 6. Answer the first question

Read the question, type a short answer, and select **Submit Answer**. Keep it brief on purpose so you can see what the grader flags.

## 7. Read your feedback

The feedback card shows a verdict badge, a score out of 100, strengths, gaps and one next step. Open **Checklist** under the score: these are the criteria the grader checked. The score is simply the share of criteria met, so you can see exactly why you got it.

## 8. Answer one more, then end

The next question appears right away; it was written while you were answering. Give a fuller answer this time, then select **End Interview**.

## 9. Read your report

The report shows your average score, questions answered, readiness band and verdict tally, then your key strengths, focus areas and a recommended next step.

## What you've done

You ran a full session: research, two graded answers and a readiness report. Next:

- Try the terminal version: `python -m mock_ai.mock_interviewer.cli`
- [Switch to Claude](../how-to/switch-llm-provider.md)
- [Turn on voice](../how-to/enable-voice.md)
- [See how the scoring works](../reference/scoring.md)
