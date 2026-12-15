FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 5000
# One worker + many threads: Socket.IO needs all of a client's requests on the same process.
CMD ["gunicorn", "-w", "1", "--threads", "100", "-b", "0.0.0.0:5000", "wsgi:app"]
