import json
import yaml

import logging
import pandas as pd
from datetime import datetime
import api_request
from api_request import StatusError, RequestError, ChatMessage
from var_storage import Storage
from typing import Optional, List, Tuple, Union
from operator import itemgetter


from langchain.schema import Document
from vectorstore.genesis_pg import genesisdb

"""
######################################################################################
                                READ THIS FRIST
######################################################################################

Function MUST be of one of the following forms:

def abc(parameter1, parameter2, ..., **kwargs) -> ChatMessage

def abc(parameter1, parameter2, ..., **kwargs) -> dict


First form will directly go to user.
Second form will directly go to GPT model.
Any other form will be converted to json and sent to OpenAI and repeat.


"""

LOGGER = logging.getLogger(__name__)


MAX_SENSORS_IN_STATUS = 1
"""How many sensors to give LLM to parse status"""

GENESIS_DATA_PREFIX = "/genesis/data"
GENESIS_QUERY_PREFIX = "/genesis/query"

SENSOR_TYPE_PARAM = {
    "type": "string",
    "enum": [
        "Temperature",
        "RH",
        "Door",
        "Fire",
        "Water tank",
        "Power - DG",
        "Emergency Stop",
        "Energy Meter- units",
    ],
    "description": """sensor_type is a metric type of the sensor
The extracted sensor types should be returned as a string, with each sensor type capitalized in title case
""",
}

UNIT_NAME_PARAM = {
    "type": "string",
    "description": """unit_name is a universal unit name for each location 
If we don't know the warehouse from the location name, it can be represented by '%' (e.g., 'Verna building 2 Ground Floor' is 'VER_W%_B2_GF').
If we don't know the floor from the location name, it can be represented by '%' (e.g., 'Verna Warehouse building 2' is 'VER_W1_B2_%').
If we don't know the building from the location name, it can be represented by '%' (e.g., 'Verna Warehouse 2 Ground Floor' is 'VER_W2_%_GF').
Example: 
    - 'VER_W1_B2_GF_B' corresponds to 'Verna Warehouse 1 Building 2 Ground Floor B'.
    - 'VER_W2_B5_FF_C' corresponds to 'Verna Warehouse 2 Building 5 First Floor C'.
    - 'KUD_W1_B2_GF_X_1_temp' corresponds to 'Kundai Warehouse 1 Building 2 Ground Floor X 1 Temperature'.
    - 'VER_W1_WARLVL_WARLVL_WARLVL' corresponds to 'Verna Warehouse level'.
    - 'KUD_W1_WARLVL_WARLVL_WARLVL' corresponds to 'Kundai Warehouse level'.
    - 'VER_%_B2_GF' corresponds to 'Verna building 2 Ground Floor'
    - 'VER_W1_B2_%' corresponds to 'Verna Warehouse building 2' 
    - 'VER_W2_%_GF' corresponds to 'Verna Warehouse 2 Ground Floor'""",
}

genesis = [
        # {
        #     "name": "generate_chart_data",
        #     "description": "Use to plot chart for data for a given time frame. Returns name of variable used to store chart data",
        #     "parameters": {
        #         "type": "object",
        #         "properties": {
        #             "sensor_type": SENSOR_TYPE_PARAM,
        #             "location": UNIT_NAME_PARAM,
        #             "agg_range": {
        #                 "type": "string",
        #                 "enum": ["15", "30", "1 day"],
        #                 "description": "aggregation is time period in which data is getting aggregated default 15 min aggregation",
        #             },
        #             "time_from": {
        #                 "type": "string",
        #                 "description": "oldest timestamp from user in iso8601 format",
        #             },
        #             "time_to": {
        #                 "type": "string",
        #                 "description": "latest timestamp from user in iso8601 format",
        #             },
        #         },
        #         "required": ["sensor_type", "location"],
        #     },
        # },
        # {
        #     "name": "display_chart",
        #     "description": "Use to display chart generated and data stored in a variable. Requires name of variable previously used by generating chart",
        #     "parameters": {
        #         "type": "object",
        #         "properties": {
        #             "chart_data_var": {
        #                 "type": "string"
        #             }
        #         },
        #         "required": ["chart_data_var"]
        #     },
        # },
        # Already commented 1
        # {
        #     "name": "save_report_pdf",
        #     "description": "Use to save data for given time frame",
        #     "parameters": {
        #         "type": "object",
        #         "properties": {
        #             "sensor_type": SENSOR_TYPE_PARAM,
        #             "location": UNIT_NAME_PARAM,
        #             "agg_range": {
        #                 "type": "string",
        #                 "enum": ["15", "30", "1 day"],
        #                 "description": "aggregation is time period in which data is getting aggregated default 15 min aggregation",
        #             },
        #             "time_from": {
        #                 "type": "string",
        #                 "description": "oldest timestamp from user in iso8601 format",
        #             },
        #             "time_to": {
        #                 "type": "string",
        #                 "description": "latest timestamp from user in iso8601 format",
        #             },
        #         },
        #         "required": ["sensor_type", "location"],
        #     },
        # },
    {
        "name": "get_summary_of_data",
        "description": "Use to summary of data for given time frame",
        "parameters": {
            "type": "object",
            "properties": {
                "sensor_query": {
                    "type": "string"
                },
                "methods": {
                    "type": "array",
                "items": {
                    "type": "string",
                    "enum": ["Max", "Min", "AVG","STAUS","SUMMARY"],
                    "description": "Aggregation methods are statistical methods used to summarize and analyze data. They take a collection of values and produce a single value that represents some characteristic of the dataset",
                }},
                "time_from": {
                    "type": "string",
                    "description": "oldest timestamp from user in iso8601 format",
                },
                "time_to": {
                    "type": "string",
                    "description": "latest timestamp from user in iso8601 format",
                },
                "agg_period": {
                    "type": "string",
                    "enum": ["15M", "30M", "1H", "1D"] ,
                    "description": "aggregation is time period in which data is getting aggregated default 15 min aggregation",
                },
            },
            "required": ["sensor_type", "location"],
        },
    },
    # Already commented 2
    {
        "name": "get_sensor_status",
        "description": "Use to get status/state and last reading value of the given sensor/metric (can return multiple matches). (RH and humidity), (Fire and VESDA) are synonyms. Always show sensor_name and last value. Add display unit to value when present. Round value up to 2 decimals (if it is a float). Prioritize out sensors to top.",
        "parameters": {
            "type": "object",
            "properties": {
                "sensor_query": {
                    "type": "string"
                }
                # "sensor_type": SENSOR_TYPE_PARAM,
                # "location": UNIT_NAME_PARAM,
            },
            "required": ["sensor_query"],
            # "required": ["sensor_type", "location"],
        },
    },
        # {
        #     "name": "get_sensor_value",
        #     "description": "Use to get the value or last known reading of specific sensor or metric",
        #     "parameters": {
        #         "type": "object",
        #         "properties": {
        #             "sensor_type": SENSOR_TYPE_PARAM,
        #             "location": UNIT_NAME_PARAM,
        #         },
        #         "required": ["sensor_type", "location"],
        #     },
        # },
    {
        "name": "get_unit_status",
        "description": "Use to get status of a unit such as 'b2 ff status', 'cipla value'. It returns everything relating to the given unit. Show the unit_health_state and unit_sensors_out_count when nothing specific is requested.",
        "parameters": {
            "type": "object",
            "properties": {"unit_query": {"type": "string"}},
            "required": ["unit_query"],
        },
    },
    {
        "name": "get_sensor_id",
        "description": "Use to get the sensor_id from user's query (eg: Temperature sensor id at unit x)",
        "parameters": {
            "type": "object",
            "properties": {"sensor_query": {"type": "string"}},
            "required": ["sensor_query"],
        },
    },
    {
        "name": "get_unit_id",
        "description": "Use to get the unit_id from user's query about a unit (eg: unit x id, b1 cipla id, id of unit b2 ff a)",
        "parameters": {
            "type": "object",
            "properties": {"unit_query": {"type": "string"}},
            "required": ["unit_query"],
        },
    },
    {
        "name": "get_sensor_list",
        "description": "Use to get list of sensor information. It returns list of all sensor information",
        "parameters": {
            "type": "object",
            "properties": {"sensor_query": {"type": "string"}},
            "required": ["sensor_query"],
        },
    },
        # {
        #     "name": "get_unit_list",
        #     "description": "Use to get list of unit with location information if nothing is provided pass None.",
        #     "parameters": {
        #         "type": "object",
        #         "properties": {
        #             "location": UNIT_NAME_PARAM,
        #             "format": {
        #                 "type": "string",
        #                 "enum": ["markdown_list"],
        #                 "description": "Format of output to generate. markdown_list will give an item every line with identifier, name and alias"
        #             }
        #         },
        #     },
        # },

    {
        "name": "get_units_summary",
        "description": "Use for getting units summary or unit list of a warehouse (eg. Verna warehouse unit status, how is the x warehouse faring?). `value` is count of sensor out of range. Use for individual unit status, count also.",
        "parameters": {
            "type": "object",
            "properties": {
                "warehouse_query": {
                    "type": "string"
                }
            },
            "required": ["warehouse_query"],
        },
    },
    {
        "name": "get_warehouse_summary",
        "description": "Use to get summary for a warehouse (aka landing page stats) (eg: Verna, Kudal, etc.) status such as attendance, emergencies, power and metrics out_of_range information. Can combine with `get_units_summary`. Show unit's alias in parenthesis whenever present.",
        "parameters": {
            "type": "object",
            "properties": {
                "warehouse_query": {
                    "type": "string"
                }
            },
            "required": ["warehouse_query"],
        },
    },
]


def _decode_document(doc: Document) -> Union[str, dict]:
    c_type = doc.metadata.get("content_type")
    if c_type == "yaml":
        return yaml.safe_load(doc.page_content)
    elif c_type == "json":
        return json.loads(doc.page_content)

    return doc.page_content


class NotFoundError(Exception):
    def __init__(self, *args, details=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.details = details


def _find_documents(doc_query: str, search_k: int = 1, max_distance=0.90, **filters) -> List[Document]:
    '''
    Parameters:
      :doc_query - Query to use to search
      :search_k - How many results to return. Default is a list of 1 item max.
      :max_distance - How close the distance needs to be to accept. If the distance is larger, then it is rejected.
    '''
    docs = []
    distances = []

    LOGGER.info('Document query: "%s"' % doc_query)
    docs_and_scores = genesisdb.similarity_search_with_score(
        doc_query, k=search_k, filter=filters
    )
    LOGGER.info(f"Got docs: {docs_and_scores}\n====")
    for doc, score in filter(lambda x: x[1] <= max_distance, docs_and_scores):
        docs.append(doc)
        distances.append(score)
    LOGGER.debug(f"Docs filtered: {docs}\n====")
    return docs, distances


def get_sensor_info(sensor_query: str, single_result: bool = True, max_results: int = 999) -> Union[dict, List[dict]]:
    '''Returns sensor details'''
    match_docs, distances = _find_documents(
        sensor_query,
        search_k=1 if single_result else max_results, # TODO: Does setting to None work?
        max_distance=0.85,
        type="genesis/sensor" # Find only sensors
    )
    if len(match_docs) == 0:
        raise NotFoundError(f"Sensor for query '{sensor_query}' not found")
    print("Sensor docs:", match_docs, distances)
    if single_result:
        return _decode_document(match_docs[0])
    else:
        return [_decode_document(doc) for doc in match_docs]


def get_sensor_id(sensor_query: str, return_name: bool = False):
    '''Returns only the sensor id'''
    match_docs, distances = _find_documents(
        sensor_query,
        type="genesis/sensor" # Find only sensors
    )
    if len(match_docs) == 0:
        raise NotFoundError(f"Sensor for query '{sensor_query}' not found")
    print("Sensor docs:", match_docs, distances)
    doc_content = _decode_document(match_docs[0])
    response = {"sensor_id": doc_content["sensor_id"]}
    if return_name:
        response['sensor_name'] = doc_content["sensor_given_name"]
    return response

    # (sensor_type: str, location: str):
    # para = {"sensor_type": sensor_type, "location": location}
    # try:
    #     response = api_request.get_api_response(
    #         url=GENESIS_QUERY_PREFIX + "/sensor/find", params=para
    #     )
    #     return response[0]["sensor_id"]
    # except StatusError:
    #     try:
    #         detail = response.json()
    #     except:
    #         detail = None
    #     raise NotFoundError("Sensor not found (%s at %s)" % (sensor_type, location), details=detail)


def get_unit_id(unit_query: str):
    '''Returns only the unit id'''
    match_docs, distances = _find_documents(
        unit_query,
        max_distance=0.7,
        type="genesis/warehouse/unit" # Find only units
    )
    if len(match_docs) == 0:
        raise NotFoundError(f"Unit for query '{unit_query}' not found")
    print("Unit docs:", match_docs, distances)
    doc_content = _decode_document(match_docs[0])
    return {"unit_id": doc_content["unit_id"]}
    # para = {"unit_name": unit_name}
    # try:
    #     response = api_request.get_api_response(
    #         url=GENESIS_QUERY_PREFIX + "/unit/find", params=para
    #     )
    #     return response[0]["unit_id"]
    # except StatusError:
    #     try:
    #         detail = response.json()
    #     except:
    #         detail = None
    #     raise NotFoundError("Unit not found (%s)" % unit_name, details=detail)


def get_warehouse_id(warehouse_query: str):
    '''Returns only the warehouse(location) id'''
    match_docs, distances = _find_documents(
        warehouse_query,
        type="genesis/warehouse" # Find only warehouses
    )
    if len(match_docs) == 0:
        raise NotFoundError(f"Warehouse for query '{warehouse_query}' not found")
    print("Warehouse docs:", match_docs, distances)
    doc_content = _decode_document(match_docs[0])
    return {"warehouse_id": doc_content["location_id"]}


def _get_nested_or_none(obj, *keys):
    output = obj
    try:
        for key in keys:
            output = output[key]
        return output
    except KeyError:
        return


def get_sensor_list(sensor_query :str):
    responses = []
    LOGGER.info("Fetching list of all sensors")
    for sensor in get_sensor_info(sensor_query=sensor_query, single_result=False, max_results=20):
        sensor_id,sensor_name, sensor_measure_unit, sensor_value, sensor_health = itemgetter('sensor_id', 'sensor_given_name', 'sensor_measure_unit','sensor_value','sensor_health_state')(sensor)

        responses.append({
            "sensor_id" : sensor_id,
            "sensor_name" : sensor_name,
            "measure_unit": sensor_measure_unit,
            "last_value": sensor_value, 
            "health_state" :sensor_health
        })
        LOGGER.info("Got sensor %d info", sensor_id)
    return responses





    # response = api_request.get_api_response(
    #     url=GENESIS_QUERY_PREFIX + "/sensor/list", params=None
    # )
    # # print(response)
    # if isinstance(response, list):
    #     if format == "markdown_list":
    #         return "\n".join(
    #             "- {sensor_name}: {sensor_status}".format(
    #                 # sensor_id=sensor['sensor_id'],
    #                 sensor_name=sensor["sensor_name"],
    #                 # latest_value=json.dumps(sensor.get('last_value')),
    #                 # sensor_type=sensor['sensor_type'],
    #                 sensor_status=_get_nested_or_none(
    #                     sensor, "sensor_status", "sensor_health", "code_name"
    #                 ),
    #             )
    #             for sensor in response
    #         )
    #     raise Exception("Unknown format %s" % format)
    # else:
    #     raise NotFoundError("No Sensors found")


def get_unit_list(location: str = None, format: str = "markdown_list"):
    response = api_request.get_api_response(
        url=GENESIS_QUERY_PREFIX + "/unit/list", params=None
    )
    print(response)
    if isinstance(response, list):
        if format == "markdown_list":
            return "\n".join(
                "- {unit_name}".format(
                    # unit_id=unit['unit_id'],
                    unit_name=unit["unit_urn"],
                    # unit_alias=unit['unit_alias']
                )
                for unit in response
            )
        raise Exception("Unknown format %s" % format)
    else:
        raise NotFoundError("No Unit found")


def generate_chart_data(
    sensor_type: str,
    location: str,
    agg_range: str = 15,
    time_from: str = None,
    time_to: str = None,
):
    print(sensor_type, location, agg_range, time_from, time_to)
    # print(f"getting report for sensor_id : {sensor_id} for time duration of {time_from} to {time_to} agg at {agg_range}")
    sensor_id = get_sensor_id(sensor_type, location)

    para = {
        "sensor_id": sensor_id,
        "timestamp_from": time_from,
        "timestamp_to": time_to,
    }
    try:
        print(para)
        response = api_request.get_api_response(
            url=GENESIS_DATA_PREFIX + "/report", params=para
        )
        print(response)
        return {"chart_data_var": Storage.storage.var(response)}
    except StatusError as e:
        raise Exception("Failed to generate chart: %s" % str(e))


def display_chart(chart_data_var: str) -> ChatMessage:
    try:
        chart_data = Storage.storage[chart_data_var]
    except KeyError:
        raise Exception("Need to know whch sensor to generate chart")

    preview_image_url: Optional[str] = chart_data.get("preview_image")
    interactive_plot: Optional[dict] = chart_data.get("plot_interactive")

    # [SNIP]: "Okay, here is the report plot. You can click [here]({report_url}) to view the interactive report."
    message = dict()
    message["custom"] = {}
    message["buttons"] = []
    if preview_image_url:
        message["image"] = preview_image_url
    if interactive_plot:
        message["custom"]["chart"] = interactive_plot
        message["buttons"].append(
            {"title": "Download PDF", "payload": "Download PDF report of the chart"}
        )
    return ChatMessage.parse_obj(
        message
    )  # f" url for report : {response['interactive_report_route']}"


# TODO
def save_report_pdf(
    sensor_type: str, location: str, agg_range: str = 15, time_from=None, time_to=None
):
    sensor_id = get_sensor_id(sensor_type, location)
    return ChatMessage(
        text=f"downloading pdf report for sensor_id : {sensor_id} for time duration of {time_from} to {time_to} agg at {agg_range}"
    )


# TODO: Pass final value only, use python with aggregation api

# TODO: get_summary_of_data in function list above, same. Check parameters, and required field

def get_summary_of_data(
    sensor_query: str,
    methods: str,
    time_from: str = None,
    time_to: str = None,
    agg_period: str = '15M' # Make it ENUM
):
    sensor_id_dict = get_sensor_id(sensor_query) # sensor_id_dict['sensor_id']
    para = {
        # "sensor_id": sensor_id_dict['sensor_id'],
        "start_time": time_from,
        "end_time": time_to,
        "interval": agg_period
    }

    response = api_request.get_genesis_response(api=f"/api/history/{sensor_id_dict['sensor_id']}",params=para)

    data = response['dataset']

    df = pd.DataFrame.from_dict(data)
    df = df[['x', 'y', 'state']]
    df = df.rename(columns={'x': 'timestamp', 'y': 'value', 'state': 'status'})

    function = {
        "Max" : df['value'].max(),
        "Min" : df['value'].min(),
        "AVG" : df['value'].mean()
    }
    result = {}

    for method in methods:
        result[method]=function[method]
    return result



    # TODO: Call genesis data api from metric id    /api/history/33

    # result

    # return using aggregation function method

    # response = api_request.get_api_response(
    #     url=GENESIS_DATA_PREFIX + "/sensor", params=para
    # )
    # return {"data": response["data"]}


# def get_sensor_status(sensor_type: str, location: str):
#     sensor_id = get_sensor_id(sensor_type, location)
#     para = {"sensor_id": int(sensor_id)}
#     response = api_request.get_api_response(
#         url=GENESIS_QUERY_PREFIX + "/sensor_status", params=para
#     )
#     return _get_nested_or_none(response, "sensor_status", "sensor_health", "code_name")


def get_sensor_status(sensor_query: str):
    responses = []
    sensor_list = get_sensor_info(sensor_query=sensor_query, single_result=False, max_results=MAX_SENSORS_IN_STATUS)
    for sensor in sensor_list:
        sensor_id, sensor_name, sensor_measure_unit, sensor_health, sensor_value = itemgetter('sensor_id', 'sensor_given_name', 'sensor_measure_unit','sensor_health_state','sensor_value')(sensor)

        LOGGER.info("Fetching status for sensor %s (%d)", sensor_name, sensor_id)
        responses.append({
            "sensor_name": sensor_name,
            "measure_unit": sensor_measure_unit,
            "last_value": sensor_value, 
            "health_state": sensor_health 
        })
        LOGGER.info("Got sensor %d (value: %s)", sensor_id, str(sensor_value))

    return responses


def get_unit_status(unit_query: str):
    match_docs, distances = _find_documents(
        unit_query,
        max_distance=0.7,
        type="genesis/warehouse/unit" # Find only units
    )
    if len(match_docs) == 0:
        raise NotFoundError(f"Unit for query '{unit_query}' not found")
    print("Unit docs:", match_docs, distances)
    doc_content = _decode_document(match_docs[0])
    return doc_content # NOTE: This data ISN'T from LIVE DB!

    # unit_id_dict = get_unit_id(unit_query)

    # response = api_request.get_api_response(
    #     url=GENESIS_QUERY_PREFIX + "/unit_status", params=unit_id_dict
    # )

    # return _get_nested_or_none(response, "unit_status", "unit_health", "code_name")


def get_units_summary(warehouse_query: str):
    warehouse_id_dict = get_warehouse_id(warehouse_query)
    response = api_request.get_genesis_response(api=f"/metrics/warehouse/{warehouse_id_dict['warehouse_id']}")
    response_text_summary = ""

    response_text_summary += "# Warehouse-level units\n"
    warlvl_sensors = response["wv_unit_summary"]

    warlvl_df = pd.DataFrame(warlvl_sensors)

    if len(warlvl_df) == 0:
        return "No units are present in this warehouse"

    response_text_summary += (
        "> Data format: Unit ID, `Name`, `Number of out_of_range sensors`, `Status`\n"
    )

    for lbl, unit_row in warlvl_df.iterrows():
        name = unit_row["Unit Name"]  # or ''
        # if unit_row['Unit Alias'] is not None:
        #     name += '(%s)' % unit_row['Unit Alias']
        response_text_summary += "`{}`, `{}`, `{}`\n".format(
            # unit_row['Unit Id'],
            name,
            unit_row["Value"],
            unit_row["State"],
        )

    return response_text_summary


def get_warehouse_summary(warehouse_query: str):
    '''Information about the warehouse (attendance, power, etc.)'''
    warehouse_id_dict = get_warehouse_id(warehouse_query)
    response = api_request.get_genesis_response(api=f"/locations/{warehouse_id_dict['warehouse_id']}/summary")
    return response
