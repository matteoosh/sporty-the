FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY question1 /app/question1

ENTRYPOINT ["python", "-m", "question1.cli"]
CMD ["--staging-file", "question1/examples/staging.json", "--production-file", "question1/examples/production.json", "--dry-run"]
