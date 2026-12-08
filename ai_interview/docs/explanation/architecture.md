# Architecture

One interview engine sits behind two front ends and coordinates four single-purpose agents. Research and speech sit at the edges, where they can be replaced or switched off without touching the core.

## Components

```mermaid
flowchart TB
    subgraph FE[Front ends]
        WEB[Web app<br/>app.py, Streamlit]
        CLI[Command line<br/>cli.py, Rich]
    end
    ENG[Interview engine<br/>interview.py]
    subgraph AG[Agent teams, agents/]
        PREP[Preparation]
        FUP[Follow-up]
        EVAL[Evaluation]
        OVR[Overall report]
    end
    TAV[(Tavily search<br/>tools.py)]
    NOTES[(Research notes file)]
    LLM{{LLM provider<br/>Claude or Groq}}
    SPK[Speech server<br/>model_server.py, local GPU]

    WEB --> ENG
    CLI --> ENG
    WEB -. optional .-> SPK
    ENG --> PREP & FUP & EVAL & OVR
    PREP --> TAV
    PREP -- writes --> NOTES
    NOTES -- read --> FUP & EVAL
    PREP & FUP & EVAL & OVR --> LLM
```

| Component | Responsibility | Never does |
| --- | --- | --- |
| Interview engine | Runs the session loop and passes typed data between agents | Import a UI library; talk to the user directly |
| Front ends | Collect input and render output through five callbacks | Contain interview logic |
| Preparation | Research, then the first question | Grade |
| Follow-up | The next question | Search the web |
| Evaluation | The criteria checklist and feedback | Set the score |
| Overall report | The session narrative | Change the numbers |
| Speech server | Speech-to-text and text-to-speech on 127.0.0.1 | Accept outside connections |

## One interview, end to end

```mermaid
sequenceDiagram
    actor C as Candidate
    participant E as Engine
    participant P as Preparation
    participant F as Follow-up
    participant V as Evaluation
    participant O as Overall report
    E->>P: company, role, difficulty
    Note over P: Two Tavily searches run as code first
    P-->>E: Q1 + reference answer (notes file written)
    loop each question
        E->>C: show question
        E-)F: start next question (background task)
        C->>E: answer, or end
        E->>V: question, answer, reference, rubric
        V-->>E: checklist; code computes score and verdict
        E->>C: feedback card
        F--)E: next question, usually already done
    end
    E->>O: transcript + tally and average from code
    O-->>E: narrative report
    E->>C: readiness report
    Note over E: finally: notes file deleted
```

If the candidate ends the session, the background task is cancelled. If the report agent fails, the engine shows a fallback summary; feedback already shown stands.

## The callback contract

`run_interview(config, get_user_answer, show_question, show_feedback, show_overall_evaluation, on_stage)` does no input or output itself. Each front end supplies the five functions:

| Callback | CLI | Web app |
| --- | --- | --- |
| `get_user_answer` | Terminal prompt; `0` returns `None` | Waits on a queue the UI fills |
| `show_question` | Prints a panel | Puts the question on a queue |
| `show_feedback` | Prints a scored panel | Puts the feedback dict on a queue |
| `show_overall_evaluation` | Prints the report panel | Puts the report on a queue |
| `on_stage` | Updates a spinner | Updates a status label |

Voice answers are transcribed first and then go through the same `get_user_answer` path, so no agent knows an answer was spoken.

## Threading in the web app

Streamlit reruns the whole script on every click, which can't host a long-running loop. So `app.py` runs the engine on its own thread with its own event loop (a Proactor loop on Windows) and talks to it through two queues: answers in, events out.

- `_drain_events()` is the only function that changes session state, and it runs only on Streamlit's thread, so there's no shared-state race.
- `_render_busy()` is a fragment that polls the queue twice a second, so loading states update without redrawing the page.

## Related

- [Why results are consistent](why-results-are-consistent.md)
- [Agents and schemas](../reference/agents-and-schemas.md)
- Decision records [0002](../adr/0002-research-as-code.md), [0005](../adr/0005-checklist-scoring-in-code.md), [0006](../adr/0006-frontend-agnostic-engine.md)
