import os
from dotenv import load_dotenv
import openai
import json
from datetime import datetime

import functions
# from functions import genesis, get_chart_data, save_report_pdf, get_summary_of_data

load_dotenv()
openai.api_key = os.getenv('OPENAI_API_KEY')

CONTINUE = object()


def determine_function_to_call(messages, functions):
    response = openai.ChatCompletion.create(
        model="gpt-3.5-turbo-0613",
        messages=messages,
        functions=functions,
        function_call="auto",  
    )
    return response

def get_func_response(messages,response):
    response_message = response["choices"][0]["message"]
    # print("response_message",response_message)

    if response_message.get("function_call"):
        available_functions = {
            "get_chart_data": functions.get_chart_data,
            "save_report_pdf": functions.save_report_pdf,
            "get_summary_of_data": functions.get_summary_of_data,
            "get_sensor_status": functions.get_sensor_status,
            "get_sensor_id" : functions.get_sensor_id,
            "get_unit_status": functions.get_unit_status,
            "get_warehouse_summary": functions.get_warehouse_summary,
            "get_landing_page_summary": functions.get_landing_page_summary

        }  
        function_name = response_message["function_call"]["name"]
        fuction_to_call = available_functions[function_name]
        function_args = json.loads(response_message["function_call"]["arguments"])
        args = []
        for i in function_args:
            args.append(function_args.get(i))
        print(f"{function_name}: ",function_args)

        function_response, flag = fuction_to_call(*args)
        # print("function_response: ",function_response)
        # messages.append(response_message)
        if flag:
            messages.append(
                    {
                        "role": "function",
                        "name": function_name,
                        "content": function_response,
                    }
                )
            # print("messages: ",messages)
            second_response = openai.ChatCompletion.create(
                model = 'gpt-3.5-turbo-0613',
                messages=messages,
            )
            return second_response['choices'][0]['message']['content']
        else:
            return function_response
    else:
        return response


def call_openai_completion(history):
    response = determine_function_to_call(history, functions.genesis)
    return get_func_response(history, response)

def execute_prompt(history, prompt):
    history.append({"role": "user", "content": prompt})
    return call_openai_completion(history)


history = []

def main(text):
    prompt = f"current time is {datetime.now().isoformat()}; {text}"
    response = execute_prompt(history, prompt)
    for iteration in range(10):
        if response is not CONTINUE:
            return response
        response = call_openai_completion(history)
    return response
