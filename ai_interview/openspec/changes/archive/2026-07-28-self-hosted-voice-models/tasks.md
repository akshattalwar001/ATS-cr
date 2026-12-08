## 1. Reset to a clean, spec-matching baseline

- [x] 1.1 Ran `git status`/`git log` in `mock_interviewer/`: the entire directory is untracked with zero commits ever made against it -- there is no committed baseline for these files.
- [x] 1.2 Adapted: since no commit exists to revert to, audited the existing ad-hoc `stt.py`/`tts.py`/`colab_model_server.ipynb`/`app.py` against the approved specs directly and completed whatever they were missing (see groups 2-6 below), rather than reverting.

## 2. Local model server

**Superseded: Colab + ngrok.** Repeatedly crashed the Colab kernel -- `ctranslate2>=4.5.0` needed a newer CUDA runtime than Colab's driver supported, and pinning an older `ctranslate2` to fix that hit a missing `libcudnn_ops_infer.so.8` in the same image. `colab_model_server.ipynb` is deleted; replaced by `model_server.py`, verified working directly against the local GPU.

- [x] 2.1 Deleted `mock_interviewer/colab_model_server.ipynb`.
- [x] 2.2 Created `mock_interviewer/model_server.py`. Adds the `nvidia-cublas-cu12`/`nvidia-cudnn-cu12` `bin/` directories to the DLL search path (`os.add_dll_directory` + `PATH`) before importing `faster_whisper`, guarded to `sys.platform == "win32"`.
- [x] 2.3 Loads faster-whisper `small` on `device="cuda"`, `compute_type="int8_float16"`.
- [x] 2.4 Loads the Kokoro pipeline (American English).
- [x] 2.5 Defined the FastAPI app with `GET /health`, `POST /stt`, `POST /tts`. **Found and fixed a real bug while verifying**: `WhisperModel.transcribe()` only resamples to 16kHz when given a path/file-like input -- a raw ndarray (what the original Colab-era code passed, decoded via `soundfile`) is used as-is, so a browser's native mic rate (commonly 48kHz) would have silently produced garbled transcriptions. Fixed by passing `io.BytesIO(audio_bytes)` directly so the library's own PyAV-based decoder resamples correctly.
- [x] 2.6 Added the `if __name__ == "__main__":` entrypoint, uvicorn bound to `127.0.0.1` only.
- [x] 2.7 Verified live: started `model_server.py` for real, `/health` returned `200 {"status":"ok"}`. Tested `/stt` with audio resampled to 48kHz (simulating real browser mic input) -- transcribed with zero errors, confirming the resampling fix actually works and not just that the endpoint responds. Tested `/tts` -- returned a valid 24kHz WAV, correct duration.

## 3. Local HTTP client modules

- [x] 3.1 `mock_interviewer/stt.py` is `transcribe(audio_bytes) -> str`, POSTing multipart audio to `{MODEL_SERVER_URL}/stt` and returning plain text; public signature unchanged from the Vosk version, so no call sites needed updating.
- [x] 3.2 `mock_interviewer/tts.py` is `synthesize(text) -> bytes`, POSTing JSON text to `{MODEL_SERVER_URL}/tts` and returning WAV bytes.
- [x] 3.3 Updated `MODEL_SERVER_URL` in `mock_interviewer/.env.example` (and the real local `.env`, which still had the dead ngrok URL) to default to `http://127.0.0.1:8000`.

## 4. Web UI integration

- [x] 4.1 `_speak()` in `app.py` calls `tts.synthesize()` and plays the result via `st.audio(..., autoplay=True)`; browser-`SpeechSynthesis` injection removed.
- [x] 4.2 `_speak()` tracks the last-spoken question in `st.session_state` and returns early on a repeat, so an unchanged question is not re-synthesized/replayed across reruns.
- [x] 4.3 TTS failure in `_speak()` is caught and shown only as a small caption; question display, answering, and evaluation continue unaffected.
- [x] 4.4 STT failure in the voice-mode submit handler shows `st.error(...)` and returns before appending to chat history or the interview queue -- nothing is submitted to Evaluation.
- [x] 4.5 A successful-but-empty transcript triggers `st.warning(...)` and returns without submitting, prompting a re-record.
- [x] 4.6 Flipped the caption to "Transcribed locally on your machine -- no data leaves your computer.", replacing the Colab-era "sent there for processing" text.

## 5. Update the local speech stack

- [x] 5.1 Removed `vosk`, `soundfile`, `numpy`, and `scipy` from `mock_interviewer/requirements.txt`.
- [x] 5.2 Deleted the `mock_interviewer/vosk_model/` directory (68MB) and its `.gitignore` entry.
- [x] 5.3 Grepped the package: zero remaining imports of the removed packages. Confirmed via AST inspection that `cli.py`/`interview.py` import neither `stt` nor `tts` -- the text-only path has no model-server dependency at all.
- [x] 5.4 Added `faster-whisper`, `kokoro`, `fastapi`, `uvicorn`, `python-multipart`, `soundfile`, `numpy`, `nvidia-cublas-cu12`, and `nvidia-cudnn-cu12` to `requirements.txt` -- `soundfile`/`numpy` came back too since `model_server.py` needs them server-side for TTS output encoding (`scipy` did not, since the STT resampling fix removed the only thing that needed it).

## 6. Documentation

- [x] 6.1 Updated the tech-stack table: STT row to faster-whisper `small`/`int8_float16` (self-hosted, local GPU), TTS row to Kokoro-82M (self-hosted, local GPU), both with rationale reflecting the Colab-crash-then-local-success story and the 48kHz resampling verification.
- [x] 6.2 Updated the architecture diagram to show `model_server.py` as a local process reached via `http://127.0.0.1:8000` (no tunnel), with `stt.py`/`tts.py` as its HTTP clients.
- [x] 6.3 Replaced the Colab "Voice model server" section with: run `python model_server.py` in a separate terminal, wait for the startup log line, done -- no GPU-runtime selection, no ngrok authtoken, no URL to paste (the default already matches).
- [x] 6.4 Updated the project-layout listing to list `stt.py`, `tts.py`, and `model_server.py`; dropped `colab_model_server.ipynb`. Confirmed the archive/self-hosted-voice-models links from the previous revision still resolve.

## 7. Verification

- [x] 7.1 `python -m py_compile app.py stt.py tts.py` (plus `interview.py`/`cli.py`/`agents/*.py`/`tools.py`) all pass.
- [x] 7.2 With `MODEL_SERVER_URL` unset and pointed at an unreachable host, both `stt.transcribe()` and `tts.synthesize()` raise cleanly (`KeyError` / `httpx.ConnectError`) rather than hanging or crashing uncaught -- exactly the exception types `app.py`'s existing handlers catch. Confirmed via AST inspection that `cli.py`/`interview.py` have zero dependency on `stt`/`tts`, so text mode is provably unaffected regardless of server state.
- [x] 7.3 Verified faster-whisper `small`/`int8_float16` loads and transcribes correctly on the local GPU directly (ahead of `model_server.py` existing): a synthesized spoken sample ("I would use the slow and fast pointer technique to detect a cycle") transcribed with **zero errors** -- unlike Vosk's "vast pointer" misrecognition on the same class of sentence, and unlike the Colab attempt, which never got this far.
- [x] 7.4 Verified Kokoro loads and synthesizes correctly on the local GPU directly: a full question sentence produced a real, correct-duration (~4.1s) audio clip in under 3 seconds.
- [x] 7.5 Ran `model_server.py` for real and drove the actual web UI end to end: started a real interview (Google / Software Engineer), confirmed the real Preparation agent generated a genuine question, confirmed a real `<audio autoplay>` element appeared with real Kokoro-synthesized speech (20.6s, matching the question length), submitted a real text answer and got detailed, on-topic feedback from the real Evaluation agent, and confirmed the follow-up question (already pre-fetched, no perceptible delay) produced a *different* audio clip (24.65s) rather than replaying the first one -- exactly one `/tts` call per unique question in the server log despite the busy-polling fragment rerunning every 0.5s in between. Also separately ran the full record→transcribe→evaluate→feedback pipeline with a 48kHz test recording through the real `stt.py`/`agents.evaluation` code paths, confirming voice-mode answers reach Evaluation with the same fidelity as text ones.
