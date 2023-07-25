import requests
from urllib.parse import urljoin
from dotenv import load_dotenv
import os
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Extra
import time

from requests.models import PreparedRequest


load_dotenv()

FULFILLMENT_URL = os.getenv("FULFILLMENT_URL")

GENESIS_URL = os.getenv("GENESIS_URL")

CACHE_URL = os.getenv("CACHE_URL")

GENESIS_HEADER = {"Authorization": os.getenv("GENESIS_AUTH_TOKEN")}


class StatusError(Exception):
    pass


class RequestError(Exception):
    pass


class ChatButton(BaseModel):
    title: str
    payload: str


class ChatMessage(BaseModel):
    text: Optional[str] = None
    image: Optional[str] = None
    buttons: Optional[List[ChatButton]] = None
    attachment: Optional[str] = None
    custom: Optional[Dict[str, Any]] = None

    class Config:
        extra = Extra.ignore
        exclude_unset = True
        exclude_none = True


def get_api_response(url, params):
    try:
        url = FULFILLMENT_URL + url
        for attempt in range(5):
            response = requests.get(url=url, params=params)
            if response.status_code == 200:
                data = response.json()
                return data
            elif response.status_code == 500:
                print("Attempt %d failed, trying again" % attempt)
                time.sleep(2)
                continue
        else:
            if response.status_code != 200:
                raise StatusError(
                    f"Request failed with status code: {response.status_code}"
                )
    except requests.exceptions.RequestException as e:
        raise RequestError(f"Error: {e}")


def genesis_endpoint_path(api: str, format_kwargs={}, **params) -> str:
    url = GENESIS_URL + api.format(**format_kwargs)
    req = PreparedRequest()
    req.prepare_url(url, params)
    return req.url


def get_genesis_response(api, params=None):
    try:
        url = GENESIS_URL + api
        response = requests.get(url, headers=GENESIS_HEADER, params=params)
        if response.status_code == 200:
            data = response.json()
            return data
        else:
            raise StatusError(
                f"Request ({url}) failed with status code: {response.status_code}"
            )
    except requests.exceptions.RequestException as e:
        raise RequestError(f"Error: {e}")


def generate_cache(data: bytes, filename: str):
    pass
