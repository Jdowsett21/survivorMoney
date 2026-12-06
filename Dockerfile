FROM python:3.12-slim
WORKDIR /app
COPY desk ./desk
COPY mandate.json .
RUN useradd --uid 10001 --create-home desk && mkdir state data && chown -R desk:desk /app
USER desk
EXPOSE 3000
CMD ["python", "-m", "desk.cli", "run", "--host", "0.0.0.0", "--port", "3000"]
