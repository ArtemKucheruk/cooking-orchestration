# The hosted web chat (and the deck) on asus: https://nlp.danylopatiuk.com, see deploy/README.md.
# The Groq key comes from an env file on the server at runtime, never from the image.
FROM python:3.11-slim
WORKDIR /app
ENV PIP_NO_CACHE_DIR=1 PYTHONUNBUFFERED=1 HF_HOME=/models TOKENIZERS_PARALLELISM=false

# CPU torch first (the reranker and embeddings), so pip doesn't pull the ~2.5 GB CUDA build.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app app
COPY data data
# Build the recipe index and download both models into the image, so the first question isn't a 1 GB wait.
RUN python -m app.retrieval.build_index \
 && python -c "from sentence_transformers import CrossEncoder; CrossEncoder('BAAI/bge-reranker-base')"

ENV PUBLIC=1 WEB_HOST=0.0.0.0 WEB_PORT=8502 USER_DATA=/visitors DECK_DIR=/deck
EXPOSE 8502
CMD ["python", "-m", "app.web.server"]
