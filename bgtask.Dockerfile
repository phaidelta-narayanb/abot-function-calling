FROM python:3.11.4-bullseye

# For now this is the only requirements.
# TODO: This needs to be shifted to another repo
COPY ./requirements.vectordb.txt ./requirements.txt
RUN pip install -q -r requirements.txt

# Copy all app files to /app folder
COPY . /app
