FROM python:3.11-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY scripts scripts
# Set keys and EMBER_ADMIN_KEY at run time (never bake them into the image).
# EMBER_HOSTS must list the public host name, e.g. ember.example.com
ENV EMBER_DB=/srv/data/ember.db
VOLUME /srv/data
EXPOSE 8765
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765", "--proxy-headers"]
