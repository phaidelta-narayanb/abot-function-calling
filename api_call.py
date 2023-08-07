import json
import logging
from enum import Enum
from typing import Dict, Optional, Set, Union, List

import yaml
import pandas as pd
import requests
from langchain.schema import Document

import api_request

LOGGER = logging.getLogger(__name__)


class NotFoundError(Exception):
    def __init__(self, *args, details=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.details = details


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


def genesis_warehouse_summary(warehouse_id: int):
    return api_request.get_genesis_response(api=f"/locations/{warehouse_id}/summary")


def genesis_warehouse_units_and_sensors(warehouse_id: int):
    return api_request.get_genesis_response(api=f"/metrics/warehouse/{warehouse_id}")


def genesis_sensor_data_history(
    sensor_id: int, start_time: str, end_time: str, interval: str
):
    para = {
        "start_time": start_time,
        "end_time": end_time,
        "interval": interval,
    }
    return api_request.get_genesis_response(
        api=f"/api/history/{sensor_id}", params=para
    )


def statapi_aggregation_response(
    data: Union[pd.DataFrame, pd.Series],
    method: Union[AggregationMethod, Set[AggregationMethod]] = AggregationMethod.RECENT,
    index_col: Optional[str] = None,
    datetime_col: Optional[str] = None,
    value_col: Optional[str] = None,
    **options,
) -> AggregationOut:
    response = requests.post(
        f"{api_request.STATAPI_URL}/statistics/aggregation",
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
            cls=api_request.CustomJSONEncoder,
        ),
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()

    return response.json()


def statapi_outlier_response(
    data: Union[pd.DataFrame, pd.Series],
    index_col: Optional[str] = None,
    datetime_col: Optional[str] = None,
    value_col: Optional[str] = None,
) -> AggregationOut:
    response = requests.post(
        f"{api_request.STATAPI_URL}/statistics/outliers",
        data=json.dumps(
            {
                # DataIn
                "data": data,
                "index_column_names": index_col,
                "datetime_column_names": datetime_col,
                # OutliersIn
                "outliers_column": value_col,
            },
            cls=api_request.CustomJSONEncoder,
        ),
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()

    return response.json()


""" Vectorstore """


def find_documents(
    doc_query: str, search_k: int = 1, max_distance=0.90, **filters
) -> List[Document]:
    """
    Parameters:
    :doc_query - Query to use to search
    :search_k - How many results to return. Default is a list of 1 item max.
    :max_distance - How close the dis needs to be to accept. If the distance is larger, then it is rejected.
    """
    docs = []
    distances = []

    # Lazy import
    from vectorstore.genesis_pg import genesisdb

    LOGGER.info('Document query: "%s"' % doc_query)
    docs_and_scores = genesisdb.similarity_search_with_score(
        doc_query, k=search_k, filter=filters
    )
    LOGGER.debug(f"Got docs: {docs_and_scores}\n====")
    LOGGER.info(f"Got {len(docs_and_scores)} docs ")
    for doc, score in filter(lambda x: x[1] <= max_distance, docs_and_scores):
        docs.append(doc)
        distances.append(score)
    LOGGER.info(f"Got {len(docs)} docs after filter")
    LOGGER.debug(f"Docs filtered: {docs}\n====")
    return docs, distances


def decode_document(doc: Document) -> Union[str, dict]:
    c_type = doc.metadata.get("content_type")
    if c_type == "yaml":
        return yaml.safe_load(doc.page_content)
    elif c_type == "json":
        return json.loads(doc.page_content)

    return doc.page_content


def get_sensor_id(sensor_query: str, return_name: bool = False):
    """Returns only the sensor id"""
    match_docs, distances = find_documents(
        sensor_query, type="genesis/sensor"  # Find only sensors
    )
    if len(match_docs) == 0:
        LOGGER.error(f"Sensor for query '{sensor_query}' not found")
        raise NotFoundError(f"Sensor for query '{sensor_query}' not found")
    doc_content = decode_document(match_docs[0])
    response = {"sensor_id": doc_content["sensor_id"]}
    LOGGER.info(f"sensor_id found as {doc_content['sensor_id']}")
    if return_name:
        response["sensor_name"] = doc_content["sensor_given_name"]
    return response


def get_unit_id(unit_query: str):
    """Returns only the unit id"""
    match_docs, distances = find_documents(
        unit_query,
        max_distance=0.7,
        type="genesis/warehouse/unit",  # Find only units
    )
    if len(match_docs) == 0:
        LOGGER.error(f"Unit for query '{unit_query}' not found")
        raise NotFoundError(f"Unit for query '{unit_query}' not found")
    doc_content = decode_document(match_docs[0])
    LOGGER.info(f"Unit ID found as : {doc_content['unit_id']}")
    return {"unit_id": doc_content["unit_id"]}


def get_warehouse_id(warehouse_query: str):
    """Returns only the warehouse(location) id"""
    match_docs, distances = find_documents(
        warehouse_query, type="genesis/warehouse"  # Find only warehouses
    )
    if len(match_docs) == 0:
        LOGGER.error(f"Warehouse for query '{warehouse_query}' not found")
        raise NotFoundError(f"Warehouse for query '{warehouse_query}' not found")
    doc_content = decode_document(match_docs[0])
    LOGGER.info(f"Warehouse_id found to be : {doc_content['location_id']}")
    return {"warehouse_id": doc_content["location_id"]}
