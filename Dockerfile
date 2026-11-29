FROM python:3.12-slim
WORKDIR /practice
RUN pip install --no-cache-dir "psycopg[binary]==3.2.9" "redis==5.2.1"
COPY app/ ./
COPY data/ ./data/
CMD ["python", "serve.py"]
