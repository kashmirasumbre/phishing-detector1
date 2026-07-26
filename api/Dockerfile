FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# For EC2 / docker-compose (uvicorn server).
# For Lambda deployment, build with the AWS base image instead -- see
# infra/README.md "Deploying to Lambda" for the alternate Dockerfile.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
