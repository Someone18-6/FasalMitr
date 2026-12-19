FROM python:3.11-slim
ARG WITH_TTS=false
ARG WITH_MITHI=false
ARG MITHI_REPO=Oomni/mithi-v1-flash
WORKDIR /srv
COPY requirements.txt requirements-tts.txt ./
RUN pip install --no-cache-dir -r requirements.txt
# Optional natural voice #1: Mithi (downloads the model into /models/mithi and installs its own requirements)
RUN if [ "$WITH_MITHI" = "true" ]; then \
      python -c "from huggingface_hub import snapshot_download; snapshot_download('$MITHI_REPO', local_dir='/models/mithi')" \
      && pip install --no-cache-dir -r /models/mithi/requirements.txt && python -m spacy download en_core_web_sm; fi
# Optional natural voice #2: IndicF5 (needs reference clips)
RUN if [ "$WITH_TTS" = "true" ]; then apt-get update && apt-get install -y --no-install-recommends git ffmpeg libsndfile1 && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-tts.txt; fi
COPY app ./app
EXPOSE 8000
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
