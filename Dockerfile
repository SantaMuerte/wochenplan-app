FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Europe/Berlin
COPY --chmod=u=rwX,go=rX app /app
RUN install -d -o 99 -g 100 -m 700 /data
USER 99:100
VOLUME /data
EXPOSE 8080
STOPSIGNAL SIGINT
CMD ["python", "/app/app.py"]
