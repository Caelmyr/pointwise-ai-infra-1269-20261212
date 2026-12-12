FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/src
COPY src /app/src
EXPOSE 8000
CMD ["python", "-m", "rollerbench", "--db", "/state/roller.sqlite", "serve", "--host", "0.0.0.0", "--port", "8000"]
