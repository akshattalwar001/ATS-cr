## Context

The mock interviewer currently runs speech-to-text locally (Vosk small English model, CPU) and speech synthesis in the browser (`SpeechSynthesis`). Both were chosen under a hard constraint — no paid API keys — rather than on quality, and both fall short: Vosk's word-error rate is high enough to corrupt answers before the Evaluation agent ever sees them, and the browser voice is robotic.

The first attempt at fixing this hosted faster-whisper and Kokoro on a free Colab GPU runtime (T4, 16GB VRAM), reached over an ngrok tunnel. That repeatedly crashed the whole Colab kernel: `ctranslate2>=4.5.0` needed a CUDA runtime newer than Colab's driver supported, and pinning an older `ctranslate2` to fix that hit a *different* wall — the image was missing the `libcudnn_ops_infer.so.8` shared library that older version needed. Neither direction produced a working server.

Running the same models directly on the local machine's GPU (RTX 3050 Laptop, 4GB VRAM, driver 610.62) was tried instead and verified working: `ctranslate2` (latest, unpinned) detected the GPU immediately, and once the pip-distributed CUDA runtime libraries (`nvidia-cublas-cu12`, `nvidia-cudnn-cu12`) were added to the process's DLL search path, a real spoken sample transcribed with zero errors and Kokoro produced a real audio clip in under 3 seconds. The local driver being newer than Colab's, despite having a quarter of the VRAM, turned out to matter more than raw memory headroom.

Constraints carried forward from the archived `ai-mock-interviewer` design, all still binding:
- Voice input must reuse the existing text-answer pipeline with **zero** changes to agent or evaluation logic — only the transcription step differs.
- Text-to-speech remains optional/bonus: its absence must not block any core interview functionality.
- The interview state machine stays frontend-agnostic; the CLI must remain fully functional and must not acquire a dependency on the model server.

Constraint from the Colab attempt that no longer applies: the earlier design had to account for the models living "behind a network boundary on an ephemeral, unauthenticated host." Running locally removes that boundary entirely — the model server and the Streamlit app share the same machine, so there is no tunnel, no public URL, and nothing to authenticate.

Stakeholder: the single developer running this locally for personal interview practice. Not a multi-user or production deployment.

## Goals / Non-Goals

**Goals:**
- Materially better transcription accuracy than Vosk, and materially more natural synthesized speech than browser `SpeechSynthesis` — verified directly, not assumed.
- Zero recurring cost and no paid API keys.
- Keep `stt.py` / `tts.py` as thin, swappable HTTP clients so the hosting arrangement can change later without touching `app.py` or any agent code — this held true across the Colab-to-local pivot itself, which only changed a base URL.
- Both capabilities degrade predictably when the model server is absent — which will be the normal case whenever the developer hasn't started it yet.
- Text-mode interviews and the CLI keep working with no model server at all.
- Audio never leaves the machine — restoring the privacy property Vosk had, which the Colab attempt would have given up.

**Non-Goals:**
- Real-time / streaming transcription. Not needed (see Decisions) and materially more complex.
- High availability, autoscaling, or an always-on deployment. The server is started by hand when the developer wants to practice.
- Multi-user access or tenancy on the model server.
- Speaker diarization, multi-language support, or voice cloning.
- Keeping an offline speech fallback (i.e. Vosk). Explicitly dropped (see Decisions).
- Remote/cloud hosting of any kind. Tried via Colab, abandoned after repeated crashes (see Context).

## Decisions

### Speech-to-text: faster-whisper `small`, CUDA, `int8_float16`

`faster-whisper` is a CTranslate2 reimplementation of Whisper — same model weights, several times faster with lower memory use than the reference implementation, which matters for keeping the answer→feedback turnaround tight.

`small` with `int8_float16` compute is the verified-working configuration on the local 4GB card. This is a step down in size from the `medium`/`float16` combination planned for Colab's 16GB T4 — the local GPU has a quarter of the VRAM, so the model tier had to shrink to fit safely. It is still a large step up from Vosk: the one real test run transcribed a spoken sample with zero errors, versus Vosk's "fast"→"vast" misrecognition on the same class of sentence.

Alternatives: `medium` on the local GPU is untested and may also fit (int8 quantization uses meaningfully less memory than the float16 Colab was going to use), and is worth trying as a follow-up now that the driver/library problem is solved — deferred to the Open Questions below rather than blocking this change on further tuning. `large-v3` is likely too large for 4GB even quantized and is not being pursued locally.

### Text-to-speech: Kokoro-82M

At 82M parameters Kokoro is small enough to sit alongside faster-whisper with room to spare even on 4GB, is fast, is Apache-2.0 licensed, and sounds markedly more natural than the browser's built-in voice — the specific complaint being addressed. Verified working: a full question sentence synthesized to a real, correct-duration audio clip in under 3 seconds.

Alternatives: Coqui XTTS-v2 (more expressive, supports voice cloning, but roughly an order of magnitude larger and slower for no benefit this use case needs — nobody is cloning a voice for interview questions); Piper (CPU-only and would free GPU memory entirely, but its output is closer to the robotic browser voice we are replacing).

### Transport: FastAPI on `127.0.0.1`, plain request/response HTTP

The interaction is not a stream: the user records one complete answer and gets one transcript; one question produces one audio clip. There is no partial-result consumer on either side. A streaming protocol would mean WebSocket lifecycle handling on both the server and inside Streamlit's rerun model — real complexity for no user-visible gain. Two plain POST endpoints (`/stt` taking multipart audio, `/tts` taking JSON text and returning WAV bytes) plus a `/health` probe are sufficient — unchanged from the Colab design, since this decision was never about where the server ran.

The server binds to `127.0.0.1` specifically, not `0.0.0.0` — there is no tunnel and no reason to accept connections from outside the machine, so binding loopback-only is strictly more secure than the Colab version by construction, at zero extra effort.

All audio decoding and resampling happens server-side. This is what lets the local client drop `soundfile`, `numpy`, and `scipy` and become a plain byte-forwarder — unchanged from the Colab design.

Found during local implementation: `WhisperModel.transcribe()` only resamples to the 16kHz it expects when given a path or file-like input (via its internal PyAV-based `decode_audio()`); a raw ndarray is used exactly as given. The original code (carried over from the Colab draft) decoded incoming audio with `soundfile` into a raw ndarray at whatever rate the browser recorded at, then passed that array directly — silently skipping resampling. A real browser mic commonly records at 48kHz, not 16kHz, so this would have produced garbled transcriptions despite the endpoint appearing to work. Fixed by passing the raw bytes as `io.BytesIO`, letting the library's own decoder handle it. Verified by resampling a test clip to 48kHz and confirming a zero-error transcript through the live server, not just that the endpoint returned 200.

### Endpoint authentication: not applicable

The Colab design accepted the risk of an unauthenticated public ngrok URL. That risk class doesn't exist here: the server only accepts loopback connections, so nothing outside the machine can reach it regardless of authentication. No header check is needed.

### How the server is run: a plain Python script, not a notebook

`model_server.py` is started directly (`python model_server.py`), not as a Jupyter/Colab notebook. Notebooks made sense for Colab's browser-based workflow, where cell-by-cell execution and inline output were useful for iterating against a remote GPU; none of that applies to a local background process, where a plain script is simpler to start, stop, and reason about, and has no cell-execution-order failure mode to get wrong.

### Dropping the offline fallback entirely

Vosk is removed rather than retained as a fallback for when Colab is down. Keeping it would preserve offline voice input, but at the cost of four dependencies, a 68MB checked-out model, and a branch in `stt.py` that would be exercised rarely and therefore rot. It would also reintroduce exactly the quality problem this change exists to fix — a "fallback" that silently produces bad transcripts is worse than a clear error, because the user cannot tell why the feedback was poor. Single code path; voice mode fails loudly and the user types instead.

### Failure behavior: asymmetric by design

The two capabilities fail differently because their roles differ:

- **STT failure is loud and blocking.** The transcript *is* the user's answer. Submitting a failed or empty transcription would send garbage to the Evaluation agent and burn an interview question on it. So the UI reports the failure and does not submit; the user retries or switches to text.
- **TTS failure is silent and non-blocking.** Synthesis is decoration on a question that is already displayed as text. Falling back to text-only loses nothing, which is precisely what the existing `voice-text-to-speech` spec requires. A blocking error here would be a regression.

## Risks / Trade-offs

- [The developer must remember to start `model_server.py` before each session] → Both capabilities are specified to degrade cleanly (STT: clear retryable error; TTS: silent text-only fallback), so a not-yet-started server produces a clear signal rather than a hang. Unlike the Colab version, once started it has no session time limit and needs no restart mid-practice.
- [Voice answers stay on the machine, which is a trade-off in the other direction from the Colab design] → This is a net improvement, not a risk: the "no data leaves your machine" caption that the Colab version would have had to falsify is simply true again. No action needed beyond keeping the caption accurate.
- [Removing Vosk means no voice input at all when the local server isn't running] → Accepted: quality was chosen over always-on offline capability, and text input covers the gap. Made visible to the user through a clear error rather than a silent quality drop.
- [Only 4GB VRAM locally, versus the 16GB originally planned for Colab] → Addressed by choosing `small`/`int8_float16` over `medium`/`float16` and verifying it actually works, rather than assuming Colab's headroom would carry over. Kokoro's footprint is small enough not to be a concern either way.
- [Windows-specific: `ctranslate2` doesn't automatically find the pip-installed CUDA runtime DLLs] → `model_server.py` must explicitly add `nvidia-cublas-cu12`'s and `nvidia-cudnn-cu12`'s `bin/` directories to the process `PATH`/DLL search path at startup, before importing `faster_whisper`. This was a real, non-obvious blocker during verification (`cublas64_12.dll is not found or cannot be loaded`) and must not be lost as an implementation detail — it belongs in `model_server.py` itself, not just in setup docs.
- [Cold-start latency on the first request while models load] → `model_server.py` loads both models at startup before accepting requests, so warm-up is paid once when the script starts rather than on the user's first answer.

## Migration Plan

1. Delete `mock_interviewer/colab_model_server.ipynb`; it's superseded entirely by `model_server.py` and left no committed history to preserve (see prior migration step, already completed).
2. Build `model_server.py` (dependency install, DLL-path setup, model loads, FastAPI app, `if __name__ == "__main__"` entrypoint on `127.0.0.1`), verifying each piece against the local GPU directly rather than assuming Colab's results carry over.
3. Point `stt.py`/`tts.py` at the new default (`http://127.0.0.1:8000`) — no other changes needed, since their public signatures never referenced Colab or ngrok.
4. Revert the voice-mode caption back to a "stays on your machine" message, undoing the Colab-specific correction from the previous revision of this change.
5. Update `requirements.txt` to add the model dependencies (previously deliberately excluded, since they only ran inside Colab) and docs, once the local setup flow is confirmed working end to end.

Rollback: `stt.py`/`tts.py`'s public signatures (`transcribe(audio_bytes) -> str`, `synthesize(text) -> bytes`) are unchanged by this pivot, so reverting to the Colab design (if ever wanted) is a file-level revert of `model_server.py`/`.env.example`/docs plus reinstating `pyngrok` — no call-site changes anywhere. Reverting to Vosk instead remains possible from git history, unchanged from the prior revision's rollback note.

## Open Questions

- Does `medium` also fit locally with `int8` quantization, and is it worth the latency cost over `small`? Deferred until tried directly — `small` is already a verified, working improvement over Vosk, so this is a refinement, not a blocker.
- Should `model_server.py` be started automatically by `app.py` (e.g., as a subprocess) rather than manually by the developer? Leaning manual for now: auto-start adds real complexity (process lifecycle, port conflicts, shutdown handling) for a single-user tool where "open a second terminal" is a small cost.
