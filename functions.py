import base64
import json
import logging
from enum import Enum
from operator import itemgetter
from typing import Dict, List, Optional, Type, Union

import pandas as pd
import plotly.graph_objects as pgo
import yaml
from langchain.chains import LLMChain
from langchain.llms import OpenAI
from langchain.prompts import PromptTemplate
from langchain.schema import Document

import api_request
from api_request import (
    AggregationMethod,  # get_statapi_outlier_response,
    ChatButton,
    ChatMessage,
    create_download_cache_from_url,
    genesis_endpoint_path,
    get_statapi_aggregation_response,
)
from genesis_models import AggregationInterval, GenesisItemState

LOGGER = logging.getLogger(__name__)


"""
######################################################################################
                                READ THIS FIRST
######################################################################################

Function MUST be of one of the following forms:

def abc(parameter1, parameter2, ..., **kwargs) -> ChatMessage

def abc(parameter1, parameter2, ..., **kwargs) -> dict


First form will directly go to user.
Second form will directly go to GPT model.
Any other form will be converted to json and sent to OpenAI and repeat.


"""

MAX_SENSORS_IN_STATUS = 1
"""How many sensors to give LLM to parse status"""

GENESIS_DATA_PREFIX = "/genesis/data"
GENESIS_QUERY_PREFIX = "/genesis/query"


def enum_list(enum_cls: Type[Enum]):
    return list(map(lambda c: c.value, enum_cls))


def get_sensor_type(query):
    llm = OpenAI(temperature=0.9)
    prompt = PromptTemplate(
        input_variables=["sensor_query"],
        template="""You are a sensor type extractor bot.
    select most relatable sensor type from : ['Temperature', 'RH', 'Fire','EM','Material','Solar','Man','DG','Emergency','Water tank']
    eg: 
        -"Vesda" : Fire
        -"Humidity" : RH
        -"verna B1 cipla Temperature" : Temperature
        -"verna B1 Ground floor humidity" : RH

    Question: {sensor_query}
    AI: """,
    )
    chain = LLMChain(llm=llm, prompt=prompt)
    return chain.run(query)


AGGREGATION_INTERVAL_DESCRIPTION = "Aggregation interval used to aggregate data points for the given interval, not the same as time range (eg. today). Only set if specified, else the default is 15M"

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
    {
        "name": "capabilities",
        "description": "Use to get capabilities like what you can do, functionalities, etc. Gives a list of tasks you can perform for the user.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "get_sensor_report_chart",
        "description": "Use to display chart/report plot of sensor data for the given sensor query, time frame and aggregation interval.",
        "parameters": {
            "type": "object",
            "properties": {
                "sensor_query": {"type": "string"},
                "time_from": {
                    "type": "string",
                    "description": "oldest timestamp from user in iso8601 format",
                },
                "time_to": {
                    "type": "string",
                    "description": "latest timestamp from user in iso8601 format",
                },
                "agg_interval": {
                    "type": "string",
                    "enum": enum_list(AggregationInterval),
                    "description": AGGREGATION_INTERVAL_DESCRIPTION,
                },
            },
            "required": ["sensor_query", "time_from", "time_to"],
        },
    },
    {
        "name": "download_report_as_format",
        "description": "Use to provide report of sensor data for the given sensor query, time frame and aggregation interval, in the given file format",
        "parameters": {
            "type": "object",
            "properties": {
                "sensor_query": {"type": "string"},
                "time_from": {
                    "type": "string",
                    "description": "oldest timestamp from user in iso8601 format",
                },
                "time_to": {
                    "type": "string",
                    "description": "latest timestamp from user in iso8601 format",
                },
                "agg_interval": {
                    "type": "string",
                    "enum": enum_list(AggregationInterval),
                    "description": AGGREGATION_INTERVAL_DESCRIPTION,
                },
                "file_format": {"type": "string", "enum": ["pdf", "xlsx"]},
            },
            "required": ["sensor_query", "time_from", "time_to"],
        },
    },
    {
        "name": "get_summary_of_data",
        "description": "Use to get aggregation summary of sensor data for the given sensor query, time frame and aggregation interval",
        "parameters": {
            "type": "object",
            "properties": {
                "sensor_query": {"type": "string"},
                "methods": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": enum_list(AggregationMethod),
                        "description": "Aggregation methods are statistical methods used to summarize and analyze data. They take a collection of values and produce a single value that represents some characteristic of the dataset",
                    },
                },
                "time_from": {
                    "type": "string",
                    "description": "oldest timestamp from user in iso8601 format",
                },
                "time_to": {
                    "type": "string",
                    "description": "latest timestamp from user in iso8601 format",
                },
                "agg_interval": {
                    "type": "string",
                    "enum": enum_list(AggregationInterval),
                    "description": AGGREGATION_INTERVAL_DESCRIPTION,
                },
            },
            "required": ["sensor_query", "methods", "time_from", "time_to"],
        },
    },
    {
        "name": "get_sensor_status",
        "description": "Use to get status/state and last reading value of the given sensor/metric (can return multiple matches). (RH and humidity), (Fire and VESDA) are synonyms. Always show sensor_name and last value. Add display unit to value when present. Round value up to 2 decimals (if it is a float). Prioritize out sensors to top.",
        "parameters": {
            "type": "object",
            "properties": {"sensor_query": {"type": "string"}},
            "required": ["sensor_query"],
        },
    },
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
    # {
    #     "name": "get_sensor_list",
    #     "description": "Use to get list of sensor information. It returns list of all sensor information, can be used to get status of sensors in a unit or warehouse also.",
    #     "parameters": {
    #         "type": "object",
    #         "properties": {
    #             "sensor_query": {
    #                 "type": "string",
    #                 "description": 'name or type of the sensor mentioned, or "*" for all',
    #             },
    #             "unit_filter": {
    #                 "type": "string",
    #                 "description": 'Which unit was requested, if any. "*" if all units requested, or "." if warehouse level',
    #             },
    #         },
    #         "required": ["sensor_query"],
    #     },
    # },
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
        "description": "Use for getting units summary or unit list of a warehouse (eg. Verna warehouse unit status, how is the x warehouse faring?). `value` is count of sensor out of range. Use for individual unit status, count also. Prioritize out_of_range units to top.",
        "parameters": {
            "type": "object",
            "properties": {"warehouse_query": {"type": "string"}},
            "required": ["warehouse_query"],
        },
    },
    {
        "name": "list_of_warehouses",
        "description": "Use to get list of all warehouses present",
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "get_warehouse_summary",
        "description": "Use to get summary for a warehouse (aka landing page stats) (eg: Verna, Kudal, etc.) status such as attendance, emergencies, power and metrics out_of_range information. Can combine with `get_units_summary`. Show unit's alias in parenthesis whenever present.",
        "parameters": {
            "type": "object",
            "properties": {"warehouse_query": {"type": "string"}},
            "required": ["warehouse_query"],
        },
    },
    {
        "name": "get_sensor_list_filtered_by_health_status",
        "description": "Use to get sensors list by query (unit or warehouse level either) and filtered by status (normal, inactive, out, etc.)",
        "parameters": {
            "type": "object",
            "properties": {
                "sensor_query": {
                    "type": "string",
                    "description": 'name or type of the sensor mentioned, or "*" for all',
                },
                "unit_filter": {
                    "type": "string",
                    "description": 'Which unit was requested, if any. "*" if all units requested, or "." if warehouse level',
                },
                "health_state": {
                    "type": "string",
                    "enum": enum_list(GenesisItemState),
                },
                "is_warehouse_level": {
                    "type": "boolean",
                    "description": "Whether requested for a sensor at warehouse level",
                },
            },
            "required": ["sensor_query"],
        },
    },
]


class NotFoundError(Exception):
    def __init__(self, *args, details=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.details = details


def _get_nested_or_none(self, obj, *keys):
    output = obj
    try:
        for key in keys:
            output = output[key]
        return output
    except KeyError:
        return


_state_to_marker_color: Dict[str, str] = {
    GenesisItemState.NORMAL: "green",
    GenesisItemState.OUT_OF_RANGE: "red",
    GenesisItemState.INACTIVE: "gray",
}


class Function:
    def capabilities(self, *args, **kwargs):
        return [
            "List of warehouses",
            "Warehouse summary",
            "Units summary in a warehouse",
            "Warehouse unit list",
            "Warehouse sensor status",
            "Unit-level sensor status",
            "Sensor data value aggregation [Min, Max, etc.] in given time range",
            "Sensor data chart/report",
            "Report download [PDF/XLSX]",
            "List sensors in warehouse",
            "List of units that are normal/out",
            "List of sensors that are normal/out",
            "Count of units in a warehouse that are normal/out",
            "Count of sensors in a warehouse/unit/overall that are normal/out",
        ]

    @staticmethod
    def _find_documents(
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

    def get_sensor_report_chart(
        self,
        sensor_query: str,
        time_from: str,
        time_to: str,
        agg_interval: AggregationInterval = AggregationInterval.I_15M,
    ) -> ChatMessage:
        if isinstance(agg_interval, str):
            agg_interval = AggregationInterval(agg_interval)

        data = self._get_sensor_data(sensor_query, time_from, time_to, agg_interval)

        if data is None or data.get("dataset") is None:
            LOGGER.warning(
                f"No Data received for sensor between {time_from} to {time_to}"
            )
            return ChatMessage(text="No data is available for the selected time range")

        chart = self._convert_genesis_sensor_data_to_plotly(data)
        # chart.show()

        message = dict()
        message["custom"] = {}
        message["buttons"] = []

        message["text"] = "Report: %s [%s till %s, %s interval]" % (
            chart.layout.title.text,
            time_from,
            time_to,
            # pd.to_datetime(time_from).tz_convert(tz="Asia/Kolkata").strftime("%c"),
            # pd.to_datetime(time_to).tz_convert(tz="Asia/Kolkata").strftime("%c"),
            agg_interval.value if isinstance(agg_interval, AggregationInterval) else str(agg_interval),
        )

        try:
            message["image"] = self._generate_plotly_preview_image(chart)
        except Exception as e:
            message[
                "image"
            ] = "https://tcrf.net/images/d/d6/RiseAndFallCivilizationsAtWar_bld_yechurcht.dds.png"
            LOGGER.warning("Generating preview failed:", exc_info=e)

        message["custom"]["chart"] = json.loads(chart.to_json())

        message["buttons"].extend(
            [
                ChatButton(
                    title="Download PDF", payload="Download PDF report of the chart"
                ),
                ChatButton(
                    title="Download XLSX", payload="Download XLSX report of the chart"
                ),
            ]
        )

        return ChatMessage.parse_obj(message)

    def download_report_as_format(
        self,
        sensor_query: str,
        time_from: str,
        time_to: str,
        agg_interval: AggregationInterval = AggregationInterval.I_15M,
        file_format: str = "pdf",
    ):
        if isinstance(agg_interval, str):
            agg_interval = AggregationInterval(agg_interval)

        sensor_id_dict = self.get_sensor_id(sensor_query)
        para = {
            "start_time": time_from,
            "end_time": time_to,
            "interval": agg_interval,
        }
        LOGGER.info(
            f"Fetching report for {sensor_id_dict['sensor_id']} from: {time_from} to {time_to} with interval of {agg_interval}"
        )

        _report_download_endpoint = genesis_endpoint_path(
            "/report/metric/{sensor_id}/{file_format}",
            format_kwargs={**sensor_id_dict, "file_format": file_format},
            **para,
        )

        cache_url = create_download_cache_from_url(_report_download_endpoint)

        return ChatMessage(
            text="Report ready for download: %s [%s till %s, %s interval]"
            % (
                sensor_query,  # TODO: Temporary
                time_from,
                time_to,
                # pd.to_datetime(time_from).tz_convert(tz="Asia/Kolkata").strftime("%c"),
                # pd.to_datetime(time_to).tz_convert(tz="Asia/Kolkata").strftime("%c"),
                agg_interval.value,
            ),
            attachment=cache_url.get("url", _report_download_endpoint),
        )

    # TODO: Pass final value only, use python with aggregation api

    def get_summary_of_data(
        self,
        sensor_query: str,
        methods: Union[str, List[str]],
        time_from: str = None,
        time_to: str = None,
        agg_interval: AggregationInterval = AggregationInterval.I_15M,
    ):
        if isinstance(agg_interval, str):
            agg_interval = AggregationInterval(agg_interval)

        if isinstance(methods, list):
            methods = list(map(AggregationMethod, methods))
        else:
            methods = [AggregationMethod(methods)]

        sensor_data = self._get_sensor_data(
            sensor_query, time_from, time_to, agg_interval
        )
        LOGGER.info(
            f"fetching {methods} value in data between {time_from} to {time_to} with {agg_interval} interval"
        )

        if sensor_data is None or sensor_data.get("dataset") is None:
            LOGGER.warning("No data is available for the selected time range")
            return ChatMessage(text="No data is available for the selected time range")

        # response = api_request.get_genesis_response(api=f"/api/history/{sensor_id_dict['sensor_id']}",params=para)
        # if isinstance(methods, str):
        #     methods = [methods]

        data = sensor_data["dataset"]
        df = self._sensor_data_to_df(data)

        return get_statapi_aggregation_response(df, methods, "x", "x", "y")

        # df = pd.DataFrame.from_dict(data)
        # df = df[["x", "y", "state"]]
        # df = df.rename(columns={"x": "timestamp", "y": "value", "state": "status"})

        # function = {
        #     "Max": df["value"].max(),
        #     "Min": df["value"].min(),
        #     "Average": df["value"].mean(),
        # }
        # result = {}

        # for method in methods:
        #     result[method] = function[method]
        # return result

    def get_sensor_status(self, sensor_query: str):
        responses = []
        sensor_list = self.get_sensor_info(
            sensor_query=sensor_query,
            single_result=False,
            max_results=MAX_SENSORS_IN_STATUS,
        )
        for sensor in sensor_list:
            (
                sensor_id,
                sensor_name,
                sensor_measure_unit,
                sensor_health,
                sensor_value,
            ) = itemgetter(
                "sensor_id",
                "sensor_given_name",
                "sensor_measure_unit",
                "sensor_health_state",
                "sensor_value",
            )(
                sensor
            )

            responses.append(
                {
                    "sensor_name": sensor_name,
                    "measure_unit": sensor_measure_unit,
                    "last_value": sensor_value,
                    "health_state": sensor_health,
                }
            )
            LOGGER.info("Got sensor %d (value: %s)", sensor_id, str(sensor_value))

        return responses

    def get_unit_status(self, unit_query: str):
        match_docs, distances = self._find_documents(
            unit_query,
            max_distance=0.7,
            type="genesis/warehouse/unit",  # Find only units
        )
        if len(match_docs) == 0:
            LOGGER.error(f"Unit for query '{unit_query}' not found")
            raise NotFoundError(f"Unit for query '{unit_query}' not found")
        doc_content = self._decode_document(match_docs[0])
        return doc_content  # NOTE: This data ISN'T from LIVE DB!

    def get_units_summary(self, warehouse_query: str):
        warehouse_id_dict = self.get_warehouse_id(warehouse_query)
        response = api_request.get_genesis_response(
            api=f"/metrics/warehouse/{warehouse_id_dict['warehouse_id']}"
        )
        response_text_summary = ""

        response_text_summary += "# Warehouse-level units\n"
        warlvl_sensors = response["wv_unit_summary"]

        warlvl_df = pd.DataFrame(warlvl_sensors)

        if len(warlvl_df) == 0:
            LOGGER.warning("No units are present in this warehouse")
            return "No units are present in this warehouse"

        response_text_summary += "> Data format: Unit ID, `Name`, `Number of out_of_range sensors`, `Status`\n"

        for lbl, unit_row in warlvl_df.iterrows():
            # name = unit_row["Unit Name"]  # or ''
            if unit_row["Unit Alias"] is not None:
                name = unit_row["Unit Alias"]
            else:
                name = unit_row["Unit Name"]

                # name += '(%s)' % unit_row['Unit Alias']
            response_text_summary += "`{}`, `{}`, `{}`\n".format(
                # unit_row['Unit Id'],
                name,
                unit_row["Value"],
                unit_row["State"],
            )

        return response_text_summary

    def get_warehouse_summary(self, warehouse_query: str):
        """Information about the warehouse (attendance, power, etc.)"""
        warehouse_id_dict = self.get_warehouse_id(warehouse_query)
        LOGGER.info(
            f"Fetching warehouse level summary for warehouse id : {warehouse_id_dict['warehouse_id']}"
        )
        response = api_request.get_genesis_response(
            api=f"/locations/{warehouse_id_dict['warehouse_id']}/summary"
        )
        return response

    def get_sensor_list(
        self,
        sensor_query: str,
        unit_filter: Optional[str] = None,
        is_warehouse_level: Optional[bool] = None,
    ):
        responses = []
        LOGGER.info("Fetching list of all sensors")
        filter_unit_id = None

        if unit_filter is not None and len(unit_filter) > 0:
            if unit_filter != "*":
                if unit_filter == "." or is_warehouse_level:
                    # Warehouse-level
                    filter_unit_id = {"unit_id": 10}  # TODO: This is hardcoded now
                else:
                    filter_unit_id = self.get_unit_id(unit_filter)

        LOGGER.info("Unit filter: %s", str(filter_unit_id))

        for sensor in self.get_sensor_info(
            sensor_query=sensor_query, single_result=False, max_results=999
        ):
            (
                sensor_id,
                sensor_name,
                sensor_measure_unit,
                sensor_value,
                sensor_health,
            ) = itemgetter(
                "sensor_id",
                "sensor_given_name",
                "sensor_measure_unit",
                "sensor_value",
                "sensor_health_state",
            )(
                sensor
            )

            if sensor_id is None:
                sensor_id = -1

            if filter_unit_id is not None:
                if sensor["sensor_unit_at"]["unit_id"] != filter_unit_id["unit_id"]:
                    continue

            responses.append(
                {
                    "sensor_id": sensor_id,
                    "sensor_name": sensor_name,
                    "measure_unit": sensor_measure_unit,
                    "last_value": sensor_value,
                    "health_state": sensor_health,
                }
            )
            LOGGER.debug("Got sensor id %d (unit %d)", sensor_id, sensor["sensor_unit_at"]["unit_id"])
        return responses

    def get_sensor_id(self, sensor_query: str, return_name: bool = False):
        """Returns only the sensor id"""
        match_docs, distances = self._find_documents(
            sensor_query, type="genesis/sensor"  # Find only sensors
        )
        if len(match_docs) == 0:
            LOGGER.error(f"Sensor for query '{sensor_query}' not found")
            raise NotFoundError(f"Sensor for query '{sensor_query}' not found")
        doc_content = self._decode_document(match_docs[0])
        response = {"sensor_id": doc_content["sensor_id"]}
        LOGGER.info(f"sensor_id found as {doc_content['sensor_id']}")
        if return_name:
            response["sensor_name"] = doc_content["sensor_given_name"]
        return response

    def get_unit_id(self, unit_query: str):
        """Returns only the unit id"""
        match_docs, distances = self._find_documents(
            unit_query,
            max_distance=0.7,
            type="genesis/warehouse/unit",  # Find only units
        )
        if len(match_docs) == 0:
            LOGGER.error(f"Unit for query '{unit_query}' not found")
            raise NotFoundError(f"Unit for query '{unit_query}' not found")
        doc_content = self._decode_document(match_docs[0])
        LOGGER.info(f"Unit ID found as : {doc_content['unit_id']}")
        return {"unit_id": doc_content["unit_id"]}

    def _get_sensor_data(
        self,
        sensor_query: str,
        time_from: str,
        time_to: str,
        agg_interval: AggregationInterval = AggregationInterval.I_15M,
    ) -> dict:
        if isinstance(agg_interval, str):
            agg_interval = AggregationInterval(agg_interval)

        sensor_id_dict = self.get_sensor_id(sensor_query)
        para = {
            "start_time": time_from,
            "end_time": time_to,
            "interval": agg_interval,
        }

        return api_request.get_genesis_response(
            api=f"/api/history/{sensor_id_dict['sensor_id']}", params=para
        )

    def _sensor_data_to_df(self, dataset: List[Dict]) -> pd.DataFrame:
        df = pd.DataFrame(dataset)
        # df.to_csv("/var/cache/abot/temp.csv")
        if not df.empty:
            df["x"] = pd.to_datetime(df["x"], format="mixed").dt.tz_convert(
                tz="Asia/Kolkata"
            )
        return df

    def _convert_genesis_sensor_data_to_plotly(self, sensor_data: dict) -> pgo.Figure:
        data, metric_name, measure_unit, control_limits, threshold = itemgetter(
            "dataset", "metric_name", "measure_unit", "control_limits", "threshold"
        )(sensor_data)

        MTR_LTL = None
        MTR_UTL = None

        df = self._sensor_data_to_df(data)

        df["lcl"] = control_limits.get("LCL")
        df["ucl"] = control_limits.get("UCL")

        if threshold is not None:
            if threshold["lower"] is not None:
                MTR_LTL = float(threshold["lower"])
                df["lth"] = MTR_LTL
            if threshold["upper"] is not None:
                MTR_UTL = float(threshold["upper"])
                df["uth"] = MTR_UTL

        _custom_data = pd.concat(
            [df["state"].str.title(), df["minmax"].apply(pd.Series)], axis=1
        )

        df["is_outlier"] = (df["y"] < df["lcl"]) | (df["y"] > df["ucl"])

        df_outliers = df[df["is_outlier"]]

        fig = pgo.Figure()

        fig.add_trace(
            pgo.Scatter(
                x=df["x"],
                y=df["y"],
                customdata=_custom_data,
                mode="lines+markers",
                line_shape="spline",
                line={"color": "black"},
                name=metric_name,
                marker=dict(
                    symbol="circle",
                    size=8,
                    color=df["state"]
                    .map(lambda s: s.upper())
                    .map(_state_to_marker_color),
                    opacity=0.9,
                ),
                hovertemplate=f"%{{y}} {measure_unit[0]} (%{{customdata[0]}})<br>Low: %{{customdata[1]:.2f}}  High: %{{customdata[2]:.2f}}<br><extra></extra>",
            )
        )

        if not df_outliers.empty:
            fig.add_trace(
                pgo.Scatter(
                    x=df_outliers["x"],
                    y=df_outliers["y"],
                    mode="markers",
                    name="Outlier",
                )
            )

        fig.update_layout(
            xaxis_title="Time",
            yaxis_title="%s (%s)" % tuple(measure_unit[::-1]),
            title="%s for %s" % (measure_unit[-1], metric_name),
            hovermode="x unified",
        )

        """ Threshold lines """

        # UCL
        fig.add_trace(
            pgo.Scatter(
                x=df["x"],
                y=df["ucl"],
                name="UCL",
                line_width=1,
                line_color="blue",
                line_dash="dashdot",
                mode="lines",
            )
        )

        # LCL
        fig.add_trace(
            pgo.Scatter(
                x=df["x"],
                y=df["lcl"],
                name="LCL",
                line_width=1,
                line_color="blue",
                line_dash="dashdot",
                mode="lines",
            )
        )

        if MTR_UTL is not None:
            # UTL
            fig.add_trace(
                pgo.Scatter(
                    x=df["x"],
                    y=df["uth"],
                    name="Upper Limit",
                    line_width=1,
                    line_color="red",
                    mode="lines",
                )
            )

        if MTR_LTL is not None:
            # LTL
            fig.add_trace(
                pgo.Scatter(
                    x=df["x"],
                    y=df["lth"],
                    name="Lower Limit",
                    line_width=1,
                    line_color="red",
                    mode="lines",
                )
            )

        return fig

    def _generate_plotly_preview_image(self, fig: pgo.Figure) -> str:
        img = fig.to_image(format="svg", width=640, height=360)
        return self.encode_image_uri(img, format="image/svg+xml")

    def get_sensor_info(
        self, sensor_query: str, single_result: bool = True, max_results: int = 999
    ) -> Union[dict, List[dict]]:
        """Returns sensor details"""
        if sensor_query == "*":
            sensor_query = "sensor_id"
            max_results = 999
            sensor_type = None
        else:
            sensor_type = get_sensor_type(sensor_query).strip()

        match_docs, distances = self._find_documents(
            sensor_query,
            search_k=1
            if single_result
            else max_results,  # TODO: Does setting to None work?
            max_distance=0.85,
            type="genesis/sensor",  # Find only sensors
        )
        LOGGER.info(f"Received sensor type as : {sensor_type}")

        if len(match_docs) == 0:
            LOGGER.error(f"Sensor for query '{sensor_query}' not found")
            raise NotFoundError(f"Sensor for query '{sensor_query}' not found")
        LOGGER.info(f"Found {len(match_docs)} No. of sensor_info {match_docs[0]}")
        if single_result:
            LOGGER.info(f"Found sensor_info {match_docs[0]}")
            return self._decode_document(match_docs[0])
        elif sensor_type is None:
            return [self._decode_document(doc) for doc in match_docs]
        else:
            LOGGER.info(f"Found {len(match_docs)} No. of sensor_info ")
            return [
                self._decode_document(doc)
                for doc in match_docs
                if sensor_type in self._decode_document(doc)["sensor_subtype"]
            ]

    def get_warehouse_id(self, warehouse_query: str):
        """Returns only the warehouse(location) id"""
        match_docs, distances = self._find_documents(
            warehouse_query, type="genesis/warehouse"  # Find only warehouses
        )
        if len(match_docs) == 0:
            LOGGER.error(f"Warehouse for query '{warehouse_query}' not found")
            raise NotFoundError(f"Warehouse for query '{warehouse_query}' not found")
        doc_content = self._decode_document(match_docs[0])
        LOGGER.info(f"Warehouse_id found to be : {doc_content['location_id']}")
        return {"warehouse_id": doc_content["location_id"]}

    # Unused (for now)
    def get_unit_list(self, location: str = None, format: str = "markdown_list"):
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
            LOGGER.error("Unknown format %s" % format)
            raise Exception("Unknown format %s" % format)
        else:
            LOGGER.error("No Unit Found")
            raise NotFoundError("No Unit found")

    def encode_image_uri(self, data: bytes, format="image/png") -> str:
        img_base64 = base64.b64encode(data).decode()
        return "data:%s;base64,%s" % (format, img_base64)

    def _decode_document(self, doc: Document) -> Union[str, dict]:
        c_type = doc.metadata.get("content_type")
        if c_type == "yaml":
            return yaml.safe_load(doc.page_content)
        elif c_type == "json":
            return json.loads(doc.page_content)

        return doc.page_content

    def get_sensor_list_filtered_by_health_status(
        self,
        sensor_query: str,
        unit_filter: Optional[str] = None,
        health_state: Optional[GenesisItemState] = None,
        is_warehouse_level: bool = False,
    ) -> ChatMessage:
        sensor_list = self.get_sensor_list(
            sensor_query, unit_filter=unit_filter, is_warehouse_level=is_warehouse_level
        )

        try:
            health_state = GenesisItemState(health_state)
        except ValueError:
            health_state = None

        all_filtered_sensors = [
            "- {sensor_name} - {sensor_value} ({health_state})".format(
                sensor_name=sensor["sensor_name"],
                sensor_value=sensor["last_value"],
                health_state=sensor["health_state"],
            )
            for sensor in sensor_list
            if (health_state is None) or (sensor["health_state"] == health_state.value)
        ]
        LOGGER.info(f"Filtered all sensor with sensor_health : {health_state}")

        if len(all_filtered_sensors) > 0:
            output = "\n".join(all_filtered_sensors)

            return ChatMessage(text=output)
        return ChatMessage(text="No sensors found")

    def list_of_warehouses(self):
        return ["Verna"]  # TODO: Replace stub
