FROM python:3.13-slim
WORKDIR /app
COPY requirements-stage.txt ./
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements-stage.txt
COPY . ./
USER 65534:65534
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "stage.py"]
