# Run the Abot backend server
FROM python:3.11-slim

WORKDIR /app
COPY ./requirements.txt ./requirements.deploy.txt ./
RUN pip install --no-cache-dir --upgrade -r /app/requirements.txt -r ./requirements.deploy.txt

COPY . .

ENTRYPOINT ["uvicorn", "langcorn_app:app"]
CMD ["--host=0.0.0.0", "--port=8000"]
