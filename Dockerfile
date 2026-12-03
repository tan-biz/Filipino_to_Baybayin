FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PYTHONUNBUFFERED=1
ENV FLET_FORCE_WEB=1

EXPOSE 8000

CMD ["flet", "run", "--web", "--host", "0.0.0.0", "--port", "8000", "flet_app.py"]