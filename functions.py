import json
import logging
from enum import Enum
from operator import itemgetter
from typing import List, Optional, Type, Union, Dict

from pydantic import validate_arguments

import pandas as pd
from langchain.chains import LLMChain
from langchain.prompts import PromptTemplate

import ai_llms
import utils
import api_call
from api_call import AggregationMethod, NotFoundError
from api_request import (
    ChatButton,
    ChatMessage,
    create_download_cache_from_url,
    genesis_endpoint_path,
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


def enum_list(enum_cls: Type[Enum]):
    return list(map(lambda c: c.value, enum_cls))


def get_sensor_type(query):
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
    chain = LLMChain(llm=ai_llms.function_llm, prompt=prompt)
    return chain.run(query)


def suggest_buttons(for_message: str) -> List[ChatButton]:
    response = ai_llms.function_llm.predict(
        """Determine which buttons/options to suggest to the user based on the user/AI message pair. Buttons are shown in addition to this message to add a next action to perform in a chatbot application. Output the list of buttons (not more than 3) in the following VALID JSON format:
```
buttons:
["Action 1", "Action 2"]
```
Do not include the ```. Action refers to what action can be performed. Examples are (not limited to):
{options}.
"try again" action is only shown if the AI had responded an error had occurred, like "I apologise but..." etc, otherwise don't show it. Think of any other buttons based on the situation. If none are applicable, don't include any buttons.

*Messages*
{message}

buttons:
""".format(
            options="what are your capabilities? get sensor min, get sensor max, get sensor average, get unit status, get warehouse status, out of range unit list, try again, all warehouse units, current value",
            message=for_message,
        )
    )

    try:
        return json.loads(response)
    except Exception as e:
        LOGGER.warning("Failed to generate buttons suggestion:", exc_info=e)
    return []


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
                "agg_params": {
                    "type": "object",
                    "description": "Optional additional parameters to be passed for aggregation",
                    "properties": {
                        "quantile_size": {
                            "type": "number",
                            "description": "What percentile to use for the percentile/quantile aggregation (0 - 100)",
                        },
                        "compliance_bounds": {
                            "type": "object",
                            "description": "the lower and upper bound values required by the compliance aggregation",
                            "properties": {
                                "lower_target": {"type": "number"},
                                "upper_target": {"type": "number"},
                            },
                        },
                    },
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
    {
        "name": "list_units_summary",
        "description": "Use to get units summary of a warehouse without status filter (eg. Verna warehouse unit status, how is the x warehouse faring?). `value` is count of sensor out of range. Prioritize out_of_range units to top.",
        "parameters": {
            "type": "object",
            "properties": {"warehouse_query": {"type": "string"}},
            "required": ["warehouse_query"],
        },
    },
    {
        "name": "list_units_filter_by_status",
        "description": "Use to get list of units at given warehouse filtered by status (normal, inactive, out of range, etc.)",
        "parameters": {
            "type": "object",
            "properties": {
                "warehouse_query": {"type": "string"},
                "health_state": {
                    "type": "string",
                    "enum": enum_list(GenesisItemState),
                },
            },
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
        "description": "Use to get summary for a warehouse (aka landing page stats) (eg: Verna, Kudal, etc.) status such as attendance, emergencies, power and metrics out_of_range information. Show unit's alias in parenthesis whenever present.",
        "parameters": {
            "type": "object",
            "properties": {"warehouse_query": {"type": "string"}},
            "required": ["warehouse_query"],
        },
    },
    {
        "name": "list_sensors_at_warehouse_level",
        "description": "Use to get sensors list by query (unit or warehouse level either) and filtered by status (normal, inactive, out, etc.)",
        "parameters": {
            "type": "object",
            "properties": {
                "warehouse_query": {"type": "string"},
                "health_state": {
                    "type": "string",
                    "enum": enum_list(GenesisItemState),
                },
            },
            "required": ["warehouse_query"],
        },
    },
    {
        "name": "list_sensors_filtered_by_health_status",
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


def _get_nested_or_none(self, obj, *keys):
    output = obj
    try:
        for key in keys:
            output = output[key]
        return output
    except KeyError:
        return


class Function:
    def capabilities(self, *args, **kwargs):
        return {
            "genesis_bot_capabilities": [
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
        }

    @validate_arguments
    def get_sensor_report_chart(
        self,
        sensor_query: Optional[str],
        time_from: str,
        time_to: str,
        agg_interval: AggregationInterval = AggregationInterval.I_15M,
    ) -> ChatMessage:
        if sensor_query == '*' or sensor_query is None:
            LOGGER.info("Rejecting request, sensor name not provided.")
            return ChatMessage(text="Name of the sensor?")

        data = self._get_sensor_data(sensor_query, time_from, time_to, agg_interval)

        if data is None or data.get("dataset") is None:
            LOGGER.warning(
                f"No Data received for sensor between {time_from} to {time_to}"
            )
            return ChatMessage(text="No data is available for the selected time range")

        chart = utils._convert_genesis_sensor_data_to_plotly(data)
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
            agg_interval.value
            if isinstance(agg_interval, AggregationInterval)
            else str(agg_interval),
        )

        try:
            message["image"] = utils.generate_plotly_preview_image(chart)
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

    @validate_arguments
    def download_report_as_format(
        self,
        sensor_query: Optional[str],
        time_from: str,
        time_to: str,
        agg_interval: AggregationInterval = AggregationInterval.I_15M,
        file_format: str = "pdf",
    ):
        if sensor_query == '*' or sensor_query is None:
            LOGGER.info("Rejecting request, sensor name not provided.")
            return ChatMessage(text="Name of the sensor?")

        para = {
            "start_time": time_from,
            "end_time": time_to,
            "interval": agg_interval,
        }

        sensor_id_dict = api_call.get_sensor_id(sensor_query)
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

    @validate_arguments
    def get_summary_of_data(
        self,
        sensor_query: Optional[str] = None,
        methods: Union[AggregationMethod, List[AggregationMethod]] = AggregationMethod.RECENT,
        time_from: str = None,
        time_to: str = None,
        agg_interval: AggregationInterval = AggregationInterval.I_15M,
        agg_params: dict = {},
    ):
        if not isinstance(methods, list):
            methods = [AggregationMethod(methods)]

        LOGGER.info(
            f"fetching {methods} value in data between {time_from} to {time_to} with {agg_interval} interval"
        )

        if sensor_query == '*' or sensor_query is None:
            LOGGER.info("Rejecting request, sensor name not provided.")
            return ChatMessage(text="Name of the sensor?")

        sensor_data = self._get_sensor_data(
            sensor_query, time_from, time_to, agg_interval
        )
        LOGGER.info("Aggregation parameters: %s", agg_params)

        if sensor_data is None or sensor_data.get("dataset") is None:
            LOGGER.warning("No data is available for the selected time range")
            return ChatMessage(text="No data is available for the selected time range")

        data = sensor_data["dataset"]
        df = utils.sensor_data_to_df(data)

        return api_call.statapi_aggregation_response(
            df, methods, "x", "x", "y", **agg_params
        )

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
        match_docs, distances = api_call.find_documents(
            unit_query,
            max_distance=0.7,
            type="genesis/warehouse/unit",  # Find only units
        )
        if len(match_docs) == 0:
            LOGGER.error(f"Unit for query '{unit_query}' not found")
            raise NotFoundError(f"Unit for query '{unit_query}' not found")
        doc_content = api_call.decode_document(match_docs[0])
        return doc_content  # NOTE: This data ISN'T from LIVE DB!

    def list_units_summary(self, warehouse_query: str):
        warehouse_id_dict = api_call.get_warehouse_id(warehouse_query)
        response = api_call.genesis_warehouse_units_and_sensors(
            warehouse_id_dict["warehouse_id"]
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
        warehouse_id_dict = api_call.get_warehouse_id(warehouse_query)
        LOGGER.info(
            f"Fetching warehouse level summary for warehouse id : {warehouse_id_dict['warehouse_id']}"
        )
        response = api_call.genesis_warehouse_summary(warehouse_id_dict["warehouse_id"])
        return response

    @validate_arguments
    def get_sensor_list(
        self,
        sensor_query: str = "*",
        unit_filter: Optional[str] = None,
        is_warehouse_level: Optional[bool] = None,
    ) -> List:
        responses = []
        LOGGER.info(
            "Fetching list of all sensors (warehouse-level: %s, unit: %s)",
            is_warehouse_level,
            unit_filter,
        )
        filter_unit_id = None

        if unit_filter is not None and len(unit_filter) > 0:
            if unit_filter != "*":
                if unit_filter == "." or is_warehouse_level:
                    # Warehouse-level
                    filter_unit_id = {"unit_id": 10}  # TODO: This is hardcoded now
                else:
                    filter_unit_id = api_call.get_unit_id(unit_filter)

        LOGGER.info("Unit filter: %s", str(filter_unit_id))

        for sensor in self.get_sensor_info(
            sensor_query=sensor_query, single_result=False, max_results=999
        ):
            sensor_id = sensor["sensor_id"]

            if sensor_id is None:
                sensor_id = -1

            if filter_unit_id is not None:
                if sensor["sensor_unit_at"]["unit_id"] != filter_unit_id["unit_id"]:
                    continue

            responses.append(sensor)

            LOGGER.debug(
                "Got sensor id %d (unit %d)",
                sensor_id,
                sensor["sensor_unit_at"]["unit_id"],
            )
        return responses

    def _get_sensor_data(
        self,
        sensor_query: str,
        time_from: str,
        time_to: str,
        agg_interval: AggregationInterval = AggregationInterval.I_15M,
    ) -> dict:
        if isinstance(agg_interval, str):
            agg_interval = AggregationInterval(agg_interval)

        sensor_id_dict = api_call.get_sensor_id(sensor_query)
        return api_call.genesis_sensor_data_history(
            sensor_id_dict["sensor_id"], time_from, time_to, agg_interval
        )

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

        match_docs, distances = api_call.find_documents(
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
            return api_call.decode_document(match_docs[0])
        elif sensor_type is None:
            return [api_call.decode_document(doc) for doc in match_docs]
        else:
            LOGGER.info(f"Found {len(match_docs)} No. of sensor_info ")
            return [
                api_call.decode_document(doc)
                for doc in match_docs
                if sensor_type in api_call.decode_document(doc)["sensor_subtype"]
            ]

    def _count_sensors_by_state(self, sensor_list) -> Dict[GenesisItemState, int]:
        counter: Dict[GenesisItemState, int] = {}
        for item_state in GenesisItemState:
            counter[item_state] = len(
                list(
                    filter(
                        lambda s: s["sensor_health_state"] == item_state, sensor_list
                    )
                )
            )
        return counter

    @validate_arguments
    def list_sensors_at_warehouse_level(
        self,
        warehouse_query: str,
        health_state: Optional[GenesisItemState] = None,
    ):
        LOGGER.info(
            "List sensors at warehouse level (%s) for health %s",
            warehouse_query,
            health_state,
        )
        sensor_list = self.get_sensor_list("*", is_warehouse_level=True)
        if health_state is None:
            # Return summary of sensors only
            sensors_counts = self._count_sensors_by_state(sensor_list)
            additional_options_btns = []
            if sensors_counts.get(GenesisItemState.OUT_OF_RANGE, 0) > 0:
                additional_options_btns.append(
                    ChatButton(
                        title="All out of range sensors",
                        payload="list warehouse out of range sensors",
                    )
                )
            if sensors_counts.get(GenesisItemState.INACTIVE, 0) > 0:
                additional_options_btns.append(
                    ChatButton(
                        title="All inactive sensors",
                        payload="list warehouse inactive sensors",
                    )
                )

            return ChatMessage(
                text="There are {num_sensors} sensors present at {warehouse_query}:\n{states_count}".format(
                    num_sensors=len(sensor_list),
                    warehouse_query=warehouse_query,
                    states_count="\n".join(
                        "- %s: %d sensors" % (item_state.value, count)
                        for item_state, count in sensors_counts.items()
                        if count > 0
                    ),
                ),
                buttons=additional_options_btns,
            )

        if len(sensor_list) == 0:
            return ChatMessage(text="No sensors present")

        def _filter(sensor) -> bool:
            return sensor["sensor_health_state"] == health_state

        return ChatMessage(
            text="\n".join(
                "- {sensor_name}: {sensor_value} {measure_unit}".format(
                    sensor_name=sensor["sensor_given_name"],
                    sensor_value=sensor["sensor_value"],
                    measure_unit=sensor.get("sensor_measure_unit") or "",
                )
                for sensor in sensor_list
                if _filter(sensor)
            )
        )

    @validate_arguments
    def list_sensors_filtered_by_health_status(
        self,
        sensor_query: str,
        unit_filter: Optional[str] = None,
        health_state: Optional[GenesisItemState] = None,
        is_warehouse_level: bool = False,
    ) -> ChatMessage:
        sensor_list = self.get_sensor_list(
            sensor_query, unit_filter=unit_filter, is_warehouse_level=is_warehouse_level
        )

        all_filtered_sensors = [
            "- {sensor_name} - {sensor_value} ({health_state})".format(
                sensor_name=sensor["sensor_name"],
                sensor_value=sensor["sensor_value"],
                health_state=sensor["sensor_health_state"],
            )
            for sensor in sensor_list
            if (health_state is None)
            or (sensor["sensor_health_state"] == health_state.value)
        ]
        LOGGER.info(f"Filtered all sensor with sensor_health : {health_state}")

        if len(all_filtered_sensors) > 0:
            output = "\n".join(all_filtered_sensors)

            return ChatMessage(text=output)
        return ChatMessage(text="No sensors found")

    def list_of_warehouses(self) -> List:
        match_docs, _ = api_call.find_documents(
            "location_id", type="genesis/warehouse", search_k=None
        )
        all_warehouses = list(map(api_call.decode_document, match_docs))
        wh_list = "\n".join(
            "- {location_alias} ({location_state})".format(
                location_alias=warehouse["location_alias"],
                location_state=warehouse["location_health_state"],
            )
            for warehouse in all_warehouses
        )

        buttons = []
        buttons.extend(
            ChatButton(
                title="%s status" % wh["location_alias"],
                payload="%s status" % wh["location_alias"],
            )
            for wh in all_warehouses
        )
        buttons.extend(
            ChatButton(
                title="%s power" % wh["location_alias"],
                payload="%s power" % wh["location_alias"],
            )
            for wh in all_warehouses
        )

        return ChatMessage(text=wh_list, buttons=buttons)

    @validate_arguments
    def list_units_filter_by_status(
        self, warehouse_query: str = None, health_state: Optional[GenesisItemState] = None
    ) -> ChatMessage:
        LOGGER.info(
            f"Getting unit list at warehouse '{warehouse_query}' with health {health_state}"
        )

        if warehouse_query == '*' or warehouse_query is None:
            LOGGER.info("Rejecting request, warehouse name not provided.")
            return ChatMessage(text="Name of the warehouse?")

        warehouse_id_dict = api_call.get_warehouse_id(warehouse_query)

        def _filter(unit) -> bool:
            return unit["unit_location_at"]["location_id"] == warehouse_id_dict[
                "warehouse_id"
            ] and (
                (unit["unit_health_state"] == health_state) if health_state else True
            )

        match_docs, _ = api_call.find_documents(
            "unit_id", type="genesis/warehouse/unit", search_k=None
        )
        all_units = list(filter(_filter, map(api_call.decode_document, match_docs)))
        if len(all_units) == 0:
            return ChatMessage(text="No units present with the given health")

        unit_list = "\n".join(
            "- {unit_alias} ({unit_state})".format(
                unit_alias=unit_obj["unit_alias"],
                unit_state=unit_obj["unit_health_state"],
            )
            for unit_obj in all_units
        )

        return ChatMessage(text=unit_list)

    @validate_arguments
    def count_sensors_in_unit(
        self, unit_query: str, health_state: Optional[GenesisItemState] = None
    ):
        return "0"

    @validate_arguments
    def count_sensors_in_warehouse(
        self, warehouse_query: str, health_state: Optional[GenesisItemState] = None
    ):
        return "0"

    @validate_arguments
    def count_units_in_warehouse(
        self, warehouse_query: str, health_state: Optional[GenesisItemState] = None
    ):
        return "0"

    @validate_arguments
    def count_warehouses(self, health_state: Optional[GenesisItemState] = None):
        return "0"
