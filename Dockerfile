FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY camwatch camwatch
COPY tools tools
COPY models models
ENV CAMWATCH_DATA=/data CAMWATCH_PORT=8080
EXPOSE 8080
CMD ["python", "-m", "camwatch.app"]
