FROM python:3.11-slim

WORKDIR /app

# Même version qu'Evidently côté client (requirements.txt) pour un format de rapports compatible
RUN pip install --no-cache-dir evidently==0.7.20

EXPOSE 8000

CMD ["evidently", "ui", "--port", "8000", "--host", "0.0.0.0"]
