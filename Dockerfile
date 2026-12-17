FROM python:3.11-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY scripts scripts
# the recorded learning run behind the memory report's chart
COPY data/learning-*.json data/
# Set keys and EMBER_ADMIN_KEY at run time (never bake them into the image).
# EMBER_HOSTS must list the public host name, e.g. ember.example.com
ENV EMBER_DB=/srv/data/ember.db
VOLUME /srv/data
EXPOSE 8765
# hosts like Render pick the port through $PORT
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8765}"]
