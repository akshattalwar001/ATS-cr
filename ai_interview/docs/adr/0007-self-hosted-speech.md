# 0007. Self-hosted speech models on a local GPU

- Status: Accepted (supersedes the original Vosk and browser speech design)
- Date: 2026-07-28

## Context

The first voice build used offline Vosk for speech-to-text, which misrecognized enough words to hurt grading, and the browser's built-in speech synthesis, which sounded robotic. Hosting on a free Colab GPU failed because of CUDA driver conflicts.

## Decision

`model_server.py` runs faster-whisper (`small`, `int8_float16`) and Kokoro on the local GPU behind FastAPI, listening only on 127.0.0.1. The web app calls it through thin HTTP clients. If it's unreachable, voice degrades to a notice and text keeps working.

## Consequences

- Audio never leaves the machine.
- The models fit a 4 GB GPU; on Windows the server wires up the pip-installed CUDA DLLs itself.
- Voice can't run in the GPU-less cloud deployment, which is text-only.
