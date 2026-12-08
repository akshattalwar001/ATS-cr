"""Local speech model server: serves faster-whisper (STT) and Kokoro (TTS) on the
local GPU behind a FastAPI app, reached over plain HTTP on 127.0.0.1:8001 only.
The ATS (app/interview/voice.py) calls it to speak questions and transcribe answers.

Run directly: `python model_server.py`. Leave it running in its own terminal
while using the web UI's voice features.
"""

import glob
import io
import os
import site
import sys

# On Windows, ctranslate2 (which faster-whisper wraps) doesn't automatically find
# the pip-installed CUDA runtime DLLs (nvidia-cublas-cu12, nvidia-cudnn-cu12) --
# without this, loading raises "cublas64_12.dll is not found or cannot be loaded"
# even though the packages are installed. Must run before importing faster_whisper.
if sys.platform == "win32":
    for site_dir in site.getsitepackages():
        for bin_dir in glob.glob(os.path.join(site_dir, "nvidia", "*", "bin")):
            os.add_dll_directory(bin_dir)
            os.environ["PATH"] = bin_dir + os.pathsep + os.environ["PATH"]

import numpy as np
import soundfile as sf
import uvicorn
from fastapi import FastAPI, UploadFile
from fastapi.responses import Response
from faster_whisper import WhisperModel
from kokoro import KPipeline
from pydantic import BaseModel

# "small" + int8_float16 is the configuration verified to fit a 4GB GPU -- see
# design.md for why this differs from the larger "medium"/float16 originally
# planned for a 16GB Colab runtime.
stt_model = WhisperModel("small", device="cuda", compute_type="int8_float16")
tts_pipeline = KPipeline(lang_code="a")  # "a" = American English

app = FastAPI()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/stt")
async def stt(audio: UploadFile):
    audio_bytes = await audio.read()
    # Pass a file-like object, not a raw ndarray: WhisperModel.transcribe() only
    # resamples to the 16kHz it expects when given a path/file-like input (via
    # decode_audio()'s PyAV-based decoder) -- a raw ndarray is used as-is, so
    # recording at the browser's native rate (commonly 48kHz) would silently
    # produce garbled transcriptions if fed in directly without this.
    segments, _ = stt_model.transcribe(io.BytesIO(audio_bytes), language="en")
    text = " ".join(segment.text.strip() for segment in segments)
    return {"text": text.strip()}


class TTSRequest(BaseModel):
    text: str


@app.post("/tts")
def tts(request: TTSRequest):
    chunks = [audio for _, _, audio in tts_pipeline(request.text, voice="af_heart")]
    waveform = np.concatenate(chunks) if len(chunks) > 1 else chunks[0]
    buffer = io.BytesIO()
    sf.write(buffer, waveform, samplerate=24000, format="WAV")
    return Response(content=buffer.getvalue(), media_type="audio/wav")


if __name__ == "__main__":
    # 8001: the ATS web app already uses 8000.
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("MODEL_SERVER_PORT", "8001")))
