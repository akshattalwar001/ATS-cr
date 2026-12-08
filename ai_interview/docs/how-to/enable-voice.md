# How to enable voice answers and spoken questions

Voice runs on a local speech server: faster-whisper (`small`, `int8_float16`) for speech-to-text and Kokoro for text-to-speech. Audio stays on your machine.

## Before you start

- An NVIDIA GPU with CUDA. The models are configured to fit in 4 GB.
- The packages in `requirements.txt`, including `nvidia-cublas-cu12` and `nvidia-cudnn-cu12`. On Windows the server adds their DLL folders itself, so no separate CUDA toolkit is needed.

## Start the speech server

In a separate terminal, from the repository root, and leave it running:

```bash
python mock_ai/mock_interviewer/model_server.py
```

Wait for `Uvicorn running on http://127.0.0.1:8000`. Both models load at startup.

Check it:

```bash
curl http://127.0.0.1:8000/health
```

The reply is `{"status":"ok"}`.

## Use it

1. Start the web app as usual.
2. Leave **Read questions aloud** ticked to hear each question.
3. Under **Answer with**, choose **Voice**, record your answer, then select **Submit Answer**.

The recording is transcribed and graded exactly like a typed answer.

## If the server isn't running

The web app shows "Spoken playback unavailable" and text answers keep working. The CLI never uses voice.

## Use a different port

Change the last line of `model_server.py` and set the same address in `.env`:

```ini
MODEL_SERVER_URL=http://127.0.0.1:8001
```
