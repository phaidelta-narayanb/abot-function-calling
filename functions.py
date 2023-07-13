import json
from datetime import datetime
import api_request


GENESIS_DATA_PREFIX = "/genesis/data"
GENESIS_QUERY_PREFIX ="/genesis/query"

genesis = [    
    {
        "name": "get_chart_data",
        "description": "Use to plot chart for data for a given time frame and return url given by function",
        "parameters": {
            "type": "object",
            "properties": {
                "sensor_type": {
                    "type": "string","enum": ["Temperature","Humidity","Door"],
                    "description": "sensor_type is a metric type of the sensor",
                },
                "unit_name": {
                    "type": "string",
                    "description": "unit_name is a universal unit name for each location eg: VER_W1_B2_FF_A is Verna Warehouse 1 Building 2 First Floor A and GOA_W2_B3_GF_B is GOA Warehouse 2 Building 3 ground floor B if information is not provided use '%' for missing data",
                },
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
            "required": ["sensor_type","unit_name"],
        },
        },
    {
            "name": "save_report_pdf",
            "description": "Use to save data for given time frame",
            "parameters": {
                "type": "object",
            "properties": {
                "sensor_type": {
                    "type": "string","enum": ["Temperature","Humidity","Door"],
                    "description": "sensor_type is a metric type of the sensor",
                },
                "unit_name": {
                    "type": "string",
                    "description": "unit_name is a universal unit name for each location eg: VER_W1_B2_FF_A is Verna Warehouse 1 Building 2 First Floor A and GOA_W2_B3_GF_B is GOA Warehouse 2 Building 3 ground floor B if information is not provided use '%' for missing data",
                },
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
                "required": ["sensor_type","unit_name"],
            },
        },
    {
            "name": "get_summary_of_data",
            "description": "Use to summary of data for given time frame",
            "parameters": {
                "type": "object",
            "properties": {
                "sensor_type": {
                    "type": "string","enum": ["Temperature","Humidity","Door"],
                    "description": "sensor_type is a metric type of the sensor",
                },
                "unit_name": {
                    "type": "string",
                    "description": "unit_name is a universal unit name for each location eg: VER_W1_B2_FF_A is Verna Warehouse 1 Building 2 First Floor A and GOA_W2_B3_GF_B is GOA Warehouse 2 Building 3 ground floor B if information is not provided use '%' for missing data",
                },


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
                "required": ["sensor_type","unit_name"],
            },
        },
        {
            "name": "get_sensor_status",
            "description": "Use to get Status/State of specific sensor or metric",
            "parameters": {
                "type": "object",
            "properties": {
                "sensor_type": {
                    "type": "string","enum": ["Temperature","Humidity","Door"],
                    "description": "sensor_type is a metric type of the sensor",
                },
                "unit_name": {
                    "type": "string",
                    "description": "unit_name is a universal unit name for each location eg: VER_W1_B2_FF_A is Verna Warehouse 1 Building 2 First Floor A and GOA_W2_B3_GF_B is GOA Warehouse 2 Building 3 ground floor B if information is not provided use '%' for missing data",
                },

            },
                "required": ["sensor_type","unit_name"],
            },
        },
        {
            "name": "get_unit_status",
            "description": "Use to get status of unit or area under each locations",
            "parameters": {
                "type": "object",
            "properties": {
                "unit_id": {
                    "type": "string",
                    "description": "all area under warehouse has are known by unit each unit has a id unit_id",
                },
            },
                "required": ["unit_id"],
            },
        },
        {
            "name": "get_sensor_id",
            "description": "Use to get sensor_id with sensor_type and location information",
            "parameters": {
                "type": "object",
            "properties": {
                "sensor_type": {
                    "type": "string","enum": ["Temperature","Humidity","Door"],
                    "description": "sensor_type is a metric type of the sensor",
                },
                "unit_name": {
                    "type": "string",
                    "description": "unit_name is a universal unit name for each location eg: VER_W1_B2_FF_A is Verna Warehouse 1 Building 2 First Floor A and GOA_W2_B3_GF_B is GOA Warehouse 2 Building 3 ground floor B if information is not provided use '%' for missing data",
                },

            },
                "required": ["sensor_type","unit_name"],
            },
        },
    
            ]

def get_sensor_id(sensor_type: str, location: str):
    para = {
         "sensor_type":sensor_type,
         "location": location
    }
    response = api_request.get_api_response(url=GENESIS_QUERY_PREFIX+'/sensor/find',params=para)
    print("response : ", response)
    try :
        return str(response[0]['sensor_id']),True
    except TypeError:
         return "Sensor not found",False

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
        return sensor_id

def save_report_pdf(sensor_type: str, location: str, agg_range : str = 15, time_from=None, time_to=None):
    sensor_id , flag = get_sensor_id(sensor_type, location)
    if flag:    
        return f"downloading pdf report for sensor_id : {sensor_id} for time duration of {time_from} to {time_to} agg at {agg_range}",False
    else:
        return sensor_id
    
def get_summary_of_data(sensor_type: str, location: str, method, time_from=None, time_to=None):
    sensor_id , flag = get_sensor_id(sensor_type, location)
    if flag:
        para = {
            "sensor_id":sensor_id,
            "timestamp_from":time_from,
            "timestamp_to":time_to
        }
        response = api_request.get_api_response(url=GENESIS_DATA_PREFIX+'/sensor',params=para)
        return json.dumps({'data':response['data'][:10]}),True
    else:
        return sensor_id

def get_sensor_status(sensor_type: str, location: str):
    sensor_id , flag = get_sensor_id(sensor_type, location)
    if flag:
        para={
            "sensor_id": int(sensor_id)
        }
        response = api_request.get_api_response(url=GENESIS_QUERY_PREFIX+'/sensor_status',params=para)
        return response['sensor_status']['sensor_health']['code_name'],True
    else:
        return sensor_id

def get_unit_status(unit_id : int):
    para={
        "unit_id": unit_id
    }
    response = api_request.get_api_response(url=GENESIS_QUERY_PREFIX+'/unit_status',params=para)
    return response['unit_status']['unit_health']['code_name'], True

def get_warehouse_summary(wareshouse_id : int):
        para={
        "wareshouse_id": wareshouse_id
    }
    