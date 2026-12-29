FROM python:3.11-slim

WORKDIR /app

# Même version qu'Evidently côté client (requirements.txt) pour un format de rapports compatible
# pandas figé comme dans requirements.txt : evidently 0.7.20 ne fonctionne pas avec pandas 3
RUN pip install --no-cache-dir evidently==0.7.20 pandas==2.3.3

EXPOSE 8000

CMD ["evidently", "ui", "--port", "8000", "--host", "0.0.0.0"]
