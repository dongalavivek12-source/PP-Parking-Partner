FROM python:3.12-slim
WORKDIR /app
COPY . /app
ENV HOST=0.0.0.0
ENV PORT=8000
ENV PARKING_DB_PATH=/var/data/parking.sqlite3
EXPOSE 8000
CMD ["python", "server.py"]
