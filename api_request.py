import requests
from dotenv import load_dotenv
import os
import re
import io

from api_cache import REQUESTS_CACHE
from config import APISettings

from enum import Enum

from requests_cache import CachedSession
import pandas as pd
from datetime import datetime
import json
import logging
from typing import Optional, Union, List, Dict, Any, Set
from pydantic import BaseModel, Extra
import time

from tqdm import tqdm
from tqdm.contrib.logging import logging_redirect_tqdm

from requests.models import PreparedRequest


load_dotenv()

LOGGER = logging.getLogger(__name__)


_api_settings = APISettings()


DOWNLOAD_CHUNK_SIZE = 0x1000
"""Bytes chunk size used to download content"""

DOWNLOAD_TIMEOUT = 60 * 3


FULFILLMENT_URL = os.getenv("FULFILLMENT_URL")

GENESIS_URL = os.getenv("GENESIS_URL")

CACHE_URL = os.getenv("CACHE_URL")

STATAPI_URL = os.getenv("STATAPI_URL")

GENESIS_HEADER = {"Authorization": os.getenv("GENESIS_AUTH_TOKEN")}


cached_session = CachedSession(
    backend=REQUESTS_CACHE,
    expire_after=_api_settings.requests_cache_expiry
)


class StatusError(Exception):
    pass


class RequestError(Exception):
    pass


class ChatButton(BaseModel):
    title: str
    payload: str


class AggregationMethod(str, Enum):
    RECENT = "recent"
    AVERAGE = "average"
    MINIMUM = "minimum"
    MAXIMUM = "maximum"
    STDDEV = "stddev"
    MEDIAN = "median"
    COUNT = "count"
    COMPLIANCE = "compliance"
    QUANTILE = "quantile"
    SUMMARY = "summary"


AggregationOut = Dict[AggregationMethod, Union[float, int]]


class CustomJSONEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, pd.DataFrame):
            return o.to_dict(orient="records")
        if isinstance(o, pd.Series):
            return o.to_dict()
        if isinstance(o, (pd.Timestamp, datetime)):
            return o.isoformat()
        if isinstance(o, set):
            return list(o)
        LOGGER.warning("Custom JSON encoder couldn't encode %s.", str(type(o)))
        return super().default(o)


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


def get_statapi_aggregation_response(
    data: Union[pd.DataFrame, pd.Series],
    method: Union[AggregationMethod, Set[AggregationMethod]] = AggregationMethod.RECENT,
    index_col: Optional[str] = None,
    datetime_col: Optional[str] = None,
    value_col: Optional[str] = None,
    **options,
) -> AggregationOut:
    response = requests.post(
        "http://localhost:8001/statistics/aggregation",
        data=json.dumps(
            {
                # DataIn
                "data": data,
                "index_column_names": index_col,
                "datetime_column_names": datetime_col,
                # AggregationIn
                "method": method,
                "aggregation_column": value_col,
                "aggregation_options": options,
            },
            cls=CustomJSONEncoder,
        ),
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()

    return response.json()


def get_statapi_outlier_response(
    data: Union[pd.DataFrame, pd.Series],
    index_col: Optional[str] = None,
    datetime_col: Optional[str] = None,
    value_col: Optional[str] = None,
) -> AggregationOut:
    response = requests.post(
        f"{STATAPI_URL}/statistics/outliers",
        data=json.dumps(
            {
                # DataIn
                "data": data,
                "index_column_names": index_col,
                "datetime_column_names": datetime_col,
                # OutliersIn
                "outliers_column": value_col,
            },
            cls=CustomJSONEncoder,
        ),
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()

    return response.json()


def genesis_endpoint_path(api: str, format_kwargs={}, **params) -> str:
    url = GENESIS_URL + api.format(**format_kwargs)
    req = PreparedRequest()
    req.prepare_url(url, params)
    return req.url


def get_genesis_response(api, params=None):
    try:
        url = GENESIS_URL + api
        response = cached_session.get(url, headers=GENESIS_HEADER, params=params)
        if response.status_code == 200:
            data = response.json()
            return data
        else:
            raise StatusError(
                f"Request ({url}) failed with status code: {response.status_code}"
            )
    except requests.exceptions.RequestException as e:
        raise RequestError(f"Error: {e}")


def get_filename_from_cd(cd):
    """
    Get filename from content-disposition
    """
    if not cd:
        return
    fname = re.findall('filename="(.+)"', cd)
    if len(fname) == 0:
        return
    return fname[0]


def create_download_cache_from_url(fetch_url: str, params=None):
    LOGGER.info('Performing download request of file at "%s"', fetch_url)
    download_response: requests.Response = cached_session.get(
        fetch_url,
        headers=GENESIS_HEADER,
        params=params,
        stream=True,
        timeout=DOWNLOAD_TIMEOUT,
    )
    download_response.raise_for_status()

    download_file_name = (
        get_filename_from_cd(download_response.headers.get("content-disposition"))
        or "download"
    )
    total_size_in_bytes = int(download_response.headers.get("content-length"))

    LOGGER.info(
        'Downloading file "%s" of size %d bytes...',
        download_file_name,
        total_size_in_bytes,
    )

    with io.BytesIO() as f:
        f.name = download_file_name
        with logging_redirect_tqdm():
            pbar = tqdm(total=total_size_in_bytes, unit="iB", unit_scale=True)
            for i, chunk in enumerate(
                download_response.iter_content(DOWNLOAD_CHUNK_SIZE)
            ):
                pbar.update(len(chunk))
                f.write(chunk)
            pbar.close()
            LOGGER.info("Downloaded %d chunks", i)
        f.seek(0)

        LOGGER.info("Uploading to cache...")
        return requests.post(CACHE_URL, files={"file": f}).json()
