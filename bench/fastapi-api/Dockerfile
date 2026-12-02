FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py .
EXPOSE 8080
# One worker per CPU core given to the container (2), with uvloop + httptools.
# Access logging is off, as for the other APIs.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080", \
     "--workers", "2", "--loop", "uvloop", "--http", "httptools", \
     "--no-access-log", "--log-level", "warning"]
