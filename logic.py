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


def determine_function_to_call(messages, functions):
    response = openai.ChatCompletion.create(
        model="gpt-3.5-turbo-0613",
        messages=messages,
        functions=functions,
        function_call="auto",  
    )
    return response


def parse_response(history, response):
    message_choice = response["choices"][0]
    message = message_choice['message']
    # print("response_message", message_choice)
    history.append(message)

    if message['role'] == 'assistant':
        if message.get("function_call"):
            function_name = message["function_call"]["name"]
            fuction_to_call = available_functions[function_name]
            function_args = json.loads(message["function_call"]["arguments"])
            # print("function_args: ",function_args)

            # print("function_response: ",function_response)

            try:
                function_response = fuction_to_call(**function_args)
                if isinstance(function_response, tuple):
                    function_response, should_parse = function_response
                else:
                    should_parse = True

                if should_parse:
                    history.append({
                        "role": "function",
                        "name": function_name,
                        "content": json.dumps(function_response)
                    })
                    return CONTINUE
                else:
                    return function_response
                # print("messages: ",messages)
                # second_response = openai.ChatCompletion.create(
                #     model = 'gpt-3.5-turbo-0613',
                #     messages=history,
                # )
                # return second_response['choices'][0]['message']['content']
            except KeyError:
                return f"Error: No such function {function_name}"

        if message['content'] is not None:
            # Simple reply from the AI
            return dict(text=message['content'])

    return response


def call_openai_completion(history):
    response = determine_function_to_call(history, functions.genesis)
    return parse_response(history, response)

def execute_prompt(history, prompt):
    history.append({"role": "user", "content": prompt})
    return call_openai_completion(history)


class LimitedList(list):
    def __init__(self, *args, maxlen: int = 100, **kwargs):
        super().__init__(*args, **kwargs)
        self.maxlen = maxlen
    def append(self, *args, **kwargs):
        super().append(*args, **kwargs)
        if len(self) > self.maxlen:
            self.pop(0)

message_history = LimitedList(maxlen=10)

PROMPT_FORMAT = '''Given the context, fulfuill the query below it. Context:
{context}
---
Query: {query}
'''

MAX_QUERY_ITERS = 10

def main(text):
    prompt = PROMPT_FORMAT.format(
        context = f"Current time: {datetime.now().isoformat()}",
        query = text
    )

    # Run query and followup messages till done, limit to max iterations
    response = execute_prompt(message_history, prompt)
    for iteration in range(MAX_QUERY_ITERS):
        if response is not CONTINUE:
            return response
        response = call_openai_completion(message_history)
    return response
