FROM python:3.10

# For now this is the only requirements.
# TODO: This needs to be shifted to another repo
COPY ./requirements.vectordb.txt ./requirements.txt
RUN pip install -q -r requirements.txt

# Copy all app files to /app folder
COPY . /app

CMD ["python", "/app/genesis_vecstore_save.py", "-l", "600"]
