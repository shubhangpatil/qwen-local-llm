FROM python:3.12-slim

WORKDIR /app

# Ensure Python prints prompts and logs immediately without buffering.
ENV PYTHONUNBUFFERED=1

RUN adduser --disabled-password --gecos "" appuser

COPY app.py .

USER appuser

CMD ["python", "app.py"]
