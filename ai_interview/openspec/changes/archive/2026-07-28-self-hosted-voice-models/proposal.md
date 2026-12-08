## Why

The shipped voice features use Vosk's small offline model for speech-to-text and the browser-native `SpeechSynthesis` API for text-to-speech. Both were adopted mid-build purely as zero-key fallbacks after Whisper and ElevenLabs API keys turned out to be unavailable — not because they were the right quality choice. In practice Vosk misrecognizes enough words that a spoken answer is measurably worse input than a typed one (verified during the prior change: "fast pointer" transcribed as "vast pointer"), and browser `SpeechSynthesis` sounds robotic. Stronger open models fix both problems without paying for any API keys.

This was first attempted on a free Colab GPU runtime, but that image's CUDA driver/cuDNN versions repeatedly conflicted with the libraries these models need, crashing the server on real requests. The local machine's own GPU (RTX 3050, 4GB VRAM, driver 610.62) turned out to run both models correctly once the pip-distributed CUDA runtime libraries (`nvidia-cublas-cu12`, `nvidia-cudnn-cu12`) were added to its DLL search path — verified directly: a spoken sample was transcribed with zero errors, and Kokoro produced real audio in under 3 seconds. Hosting locally also removes the entire class of problems Colab introduced: no tunnel, no session time limit, no URL that changes on every restart, and no public exposure to secure.

## What Changes

- Add `mock_interviewer/model_server.py`, a plain local script that loads **faster-whisper** (speech-to-text) and **Kokoro-82M** (text-to-speech) on the local GPU and serves them behind a FastAPI app listening on `127.0.0.1` only.
- Rewrite `mock_interviewer/stt.py` to POST recorded audio to the local server's `/stt` endpoint instead of running Vosk locally.
- Add `mock_interviewer/tts.py` to POST question text to the local server's `/tts` endpoint and return audio bytes.
- Replace the browser-`SpeechSynthesis` JavaScript injection in `app.py` with playback of the synthesized audio returned by that endpoint.
- Keep the voice-mode privacy caption in `app.py` accurate: local hosting means audio still never leaves the machine, restoring the property Vosk had while fixing its accuracy.
- **BREAKING (setup):** voice features now require `model_server.py` to be running in a separate process before the web UI's voice features work. Previously voice worked offline with zero setup. Text-mode interviews are unaffected either way.
- Remove the superseded local speech stack: the `vosk_model/` directory, its `.gitignore` entry, and the `vosk`, `soundfile`, `numpy`, and `scipy` dependencies. Add `faster-whisper`, `kokoro`, `fastapi`, `uvicorn`, `nvidia-cublas-cu12`, and `nvidia-cudnn-cu12` to `requirements.txt` in their place.
- Update `README.md` (tech-stack table, architecture diagram, setup steps) and `.env.example`.

## Capabilities

### New Capabilities
<!-- None. This change swaps the engines behind two existing capabilities; it introduces no new capability. -->

### Modified Capabilities
- `voice-speech-to-text`: transcription is now performed by a self-hosted model reached over HTTP rather than an unspecified engine running locally. This introduces a failure mode the offline implementation could not have — the transcription service being unreachable — which the current spec leaves undefined, so a scenario is added for it.
- `voice-text-to-speech`: synthesis is now performed by a self-hosted model reached over HTTP rather than the browser's built-in engine. The existing "text-to-speech is unavailable" scenario already describes the correct behavior for the new failure mode (fall back to text-only, no functional impact) and carries over unchanged.

## Impact

- **New file:** `mock_interviewer/model_server.py` (runs locally, in a separate process from the Streamlit app).
- **Rewritten:** `mock_interviewer/stt.py`; **new:** `mock_interviewer/tts.py` — both become thin HTTP clients against `127.0.0.1`, so all audio decoding/resampling moves server-side.
- **Modified:** `mock_interviewer/app.py` — `_speak()` and the voice-mode caption only. The interview state machine, the three agents, and the answer-evaluation pipeline are untouched; transcribed text still enters the pipeline exactly as typed text does.
- **Dependencies:** drops `vosk`, `soundfile`, `numpy`, `scipy`. Adds `faster-whisper`, `kokoro`, `fastapi`, `uvicorn`, `nvidia-cublas-cu12`, `nvidia-cudnn-cu12` to `requirements.txt` — these now run locally, so (unlike the Colab attempt) they're real project dependencies.
- **Configuration:** new `MODEL_SERVER_URL` in `.env` / `.env.example`, defaulting to `http://127.0.0.1:8000` and rarely needing to change.
- **Operational:** voice features require starting `model_server.py` in a separate terminal before use. Unlike the Colab attempt, there's no session time limit and no URL that changes between runs — start it once, leave it running.
- **Removed:** ~68MB `vosk_model/` directory.
