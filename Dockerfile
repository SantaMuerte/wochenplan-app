FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Europe/Berlin
COPY app/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore -r /tmp/requirements.txt && rm /tmp/requirements.txt
COPY --chmod=u=rwX,go=rX app /app
RUN install -d -o 99 -g 100 -m 700 /data
USER 99:100
VOLUME /data
EXPOSE 8080
STOPSIGNAL SIGINT
CMD ["python", "/app/app.py"]
