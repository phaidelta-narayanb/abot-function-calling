import json
from datetime import datetime
import api_request


GENESIS_DATA_PREFIX = "/genesis/data"
GENESIS_QUERY_PREFIX ="/genesis/query"

SENSOR_TYPE = {
                    "type": "string","enum": ["Temperature","Humidity","Door"],
                    "description": '''sensor_type is a metric type of the sensor
                    The extracted sensor types should be returned as a string, with each sensor type capitalized in title case
                    ''',
                }

UNIT_NAME = {
                    "type": "string",
                    "description": '''unit_name is a universal unit name for each location 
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
                        - 'VER_W2_%_GF' corresponds to 'Verna Warehouse 2 Ground Floor' 
                                                ''',
                }

genesis = [    
    {
        "name": "get_chart_data",
        "description": "Use to plot chart for data for a given time frame and return url given by function",
        "parameters": {
            "type": "object",
            "properties": {
                "sensor_type":SENSOR_TYPE,
                "location": UNIT_NAME,
                "agg_range":{
                    "type": "string", "enum": ["15","30","1 day"],
                    "description": "aggregation is time period in which data is getting aggregated default 15 min aggregation"
                },
                "time_from":{
                    "type": "string", 
                    "description": "oldest timestamp from user in iso8601 format"
                },
                "time_to":{
                    "type": "string", 
                    "description": "latest timestamp from user in iso8601 format"

                }
            },
            "required": ["sensor_type","location"],
        },
        },
    {
            "name": "save_report_pdf",
            "description": "Use to save data for given time frame",
            "parameters": {
                "type": "object",
            "properties": {
                "sensor_type": SENSOR_TYPE,
                "location": UNIT_NAME,
                "agg_range":{
                    "type": "string", "enum": ["15","30","1 day"],
                    "description": "aggregation is time period in which data is getting aggregated default 15 min aggregation"
                },
                "time_from":{
                    "type": "string", 
                    "description": "oldest timestamp from user in iso8601 format"
                },
                "time_to":{
                    "type": "string", 
                    "description": "latest timestamp from user in iso8601 format"

                }
            },
                "required": ["sensor_type","location"],
            },
        },
    {
            "name": "get_summary_of_data",
            "description": "Use to summary of data for given time frame",
            "parameters": {
                "type": "object",
            "properties": {
                "sensor_type": SENSOR_TYPE,
                "location": UNIT_NAME,
                "method":{
                    "type": "string", "enum": ["Max","Min","AVG"],
                    "description": "aggregation is time period in which data is getting aggregated default 15 min aggregation"
                },
                "time_from":{
                    "type": "string", 
                    "description": "oldest timestamp from user in iso8601 format"
                },
                "time_to":{
                    "type": "string", 
                    "description": "latest timestamp from user in iso8601 format"

                }
            },
                "required": ["sensor_type","location"],
            },
        },
        {
            "name": "get_sensor_status",
            "description": "Use to get Status/State of specific sensor or metric",
            "parameters": {
                "type": "object",
            "properties": {
                "sensor_type": SENSOR_TYPE,
                "location": UNIT_NAME,
            },
                "required": ["sensor_type","location"],
            },
        },
        {
            "name": "get_unit_status",
            "description": "Use to get status of unit or area under each locations",
            "parameters": {
                "type": "object",
            "properties": {
                "unit_name": UNIT_NAME,
            },
                "required": ["unit_name"],
            },
        },
        {
            "name": "get_sensor_id",
            "description": "Use to get sensor_id with sensor_type and location information",
            "parameters": {
                "type": "object",
            "properties": {
                "sensor_type": SENSOR_TYPE,
                "location": UNIT_NAME,
            },
                "required": ["sensor_type","location"],
            },
        },
        {
            "name": "get_sensor_list",
            "description": "Use to get list of sensor with sensor_type and location information if nothing is provided pass None",
            "parameters": {
                "type": "object",
            "properties": {
                "sensor_type": SENSOR_TYPE,
                "location": UNIT_NAME,
            },

            },
        },
        {
            "name": "get_unit_list",
            "description": "Use to get list of unit with location information if nothing is provided pass None",
            "parameters": {
                "type": "object",
            "properties": {
                "location": UNIT_NAME,
            },

            },
        },
                {
            "name": "get_warehouse_summary",
            "description": "Use to get Summary for warehouse level data",
            "parameters": {
                "type": "object",
            "properties": {
            },
            },
        },
                {
            "name": "get_landing_page_summary",
            "description": "Use to get Summary for landing page",
            "parameters": {
                "type": "object",
            "properties": {
            },
            },
        },
    
        ]

def get_sensor_id(sensor_type: str, location: str):
    para = {
         "sensor_type":sensor_type,
         "location": location
    }
    response = api_request.get_api_response(url=GENESIS_QUERY_PREFIX+'/sensor/find',params=para)
    try :
        return str(response[0]['sensor_id']),True
    except TypeError:
         return "Sensor not found",False

def get_sensor_list(sensor_type: str= None, location: str=None):
    response = api_request.get_api_response(url=GENESIS_QUERY_PREFIX+'/sensor/list',params=None)
    print(response)
    if isinstance(response, list):
        return response,True
    else:
         return "No Sensor found",False

def get_unit_list(location: str=None):
    response = api_request.get_api_response(url=GENESIS_QUERY_PREFIX+'/unit/list',params=None)
    print(response)
    if isinstance(response, list):
        return response,True
    else:
         return "No Unit found",False

def get_unit_id(unit_name: str):
    para = {
         "unit_name":unit_name
    }
    response = api_request.get_api_response(url=GENESIS_QUERY_PREFIX+'/unit/find',params=para)
    try :
        return str(response[0]['unit_id']),True
    except TypeError:
         return "Unit not found",False

def get_chart_data(sensor_type: str, location: str, agg_range : str = 15, time_from : str =None, time_to : str =None):
    # print(f"getting report for sensor_id : {sensor_id} for time duration of {time_from} to {time_to} agg at {agg_range}")
    sensor_id , flag = get_sensor_id(sensor_type, location)
    if flag:
        para = {
            "sensor_id":sensor_id,
            "timestamp_from":time_from,
            "timestamp_to":time_to
        }
        response = api_request.get_api_response(url=GENESIS_DATA_PREFIX+'/report',params=para)
        return f" url for report : {response['interactive_report_route']}",False
    else:
        return sensor_id, True

def save_report_pdf(sensor_type: str, location: str, agg_range : str = 15, time_from=None, time_to=None):
    sensor_id , flag = get_sensor_id(sensor_type, location)
    if flag:    
        return f"downloading pdf report for sensor_id : {sensor_id} for time duration of {time_from} to {time_to} agg at {agg_range}",False
    else:
        return sensor_id, True
    
def get_summary_of_data(sensor_type: str, location: str, method, time_from=None, time_to=None):
    sensor_id , flag = get_sensor_id(sensor_type, location)
    if flag:
        para = {
            "sensor_id":sensor_id,
            "timestamp_from":time_from,
            "timestamp_to":time_to
        }
        response = api_request.get_api_response(url=GENESIS_DATA_PREFIX+'/sensor',params=para)
        return json.dumps({'data':response['data']}),True
    else:
        return sensor_id, True

def get_sensor_status(sensor_type: str, location: str):
    sensor_id , flag = get_sensor_id(sensor_type, location)
    if flag:
        para={
            "sensor_id": int(sensor_id)
        }
        response = api_request.get_api_response(url=GENESIS_QUERY_PREFIX+'/sensor_status',params=para)
        return response['sensor_status']['sensor_health']['code_name'],True
    else:
        return sensor_id, True

def get_unit_status(unit_name : str):
    unit_id, flag = get_unit_id(unit_name)
    if flag:
        para={
            "unit_id": unit_id
        }
        response = api_request.get_api_response(url=GENESIS_QUERY_PREFIX+'/unit_status',params=para)
        return response['unit_status']['unit_health']['code_name'], True
    else:
        return "Unit Not Found",False

def get_warehouse_summary():
    response = api_request.get_genesis_response(api='/metrics/warehouse/1', params=None)
    return json.dumps(response), True

def get_landing_page_summary():
    response = api_request.get_genesis_response(api='/locations/1/summary',params=None)
    return json.dumps(response), True

    