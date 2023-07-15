import requests
from dotenv import load_dotenv
import os

load_dotenv()

fulfillment_url = "http://localhost:8001"

GENESISI_URL = "https://api.phaidelta.com/backend"


GENESISI_HEADER = {'Authorization': os.getenv('GENESIS_AUTH_TOKEN')}


def get_api_response(url, params):
    try:
        url = fulfillment_url+url
        response = requests.get(url=url,params=params)
        if response.status_code == 200:
            data = response.json()
            return data
        else:
            return f"Request failed with status code: {response.status_code}"
        
    except requests.exceptions.RequestException as e:
        return f"Error: {e}"


def get_genesis_response(api, params):
    try:
        url = GENESISI_URL+api
        response = requests.get(url, headers=GENESISI_HEADER)
        if response.status_code == 200:
            data = response.json()
            return data
        else:
            return f"Request failed with status code: {response.status_code}"        
    except requests.exceptions.RequestException as e:
        return f"Error: {e}"
        
        
        
