import os
from dotenv import load_dotenv
import openai
import json
from datetime import datetime
from uuid import uuid4

from langchain.memory import ConversationBufferMemory

import functions

# from functions import genesis, get_chart_data, save_report_pdf, get_summary_of_data

load_dotenv()

openai.api_key = os.getenv("OPENAI_API_KEY")


class Storage(dict):
    def var(self, val):
        name = uuid4().hex
        self[name] = val
        return name


CONTINUE = object()
"""Indicates a message needs more passes through OpenAI"""

MAX_QUERY_ITERS = 10
"""How many times maximum to keep calling LLM till end is reached"""


available_functions = {
    "get_chart_data": functions.get_chart_data,
    "save_report_pdf": functions.save_report_pdf,
    "get_summary_of_data": functions.get_summary_of_data,
    "get_sensor_status": functions.get_sensor_status,
    "get_sensor_id": functions.get_sensor_id,
    "get_unit_status": functions.get_unit_status,
    "get_warehouse_summary": functions.get_warehouse_summary,
    "get_landing_page_summary": functions.get_landing_page_summary,
    "get_sensor_list": functions.get_sensor_list,
    "get_unit_list": functions.get_unit_list

}  


class FunctionCallChain:
    def __init__(self, prompt: str):
        self._prompt = prompt
        self._history = []
        self._storage = Storage()
        self.memory = ConversationBufferMemory(
            memory_key="chat_history", return_messages=True
        )

    def determine_function_to_call(self, functions):
        response = openai.ChatCompletion.create(
            model="gpt-3.5-turbo-0613",
            messages=self._history,
            functions=functions,
            function_call="auto",
        )
        return response

    def parse_response(self, response):
        message_choice = response["choices"][0]
        message = message_choice["message"]
        # print("response_message", message_choice)
        self._history.append(message)

        if message["role"] == "assistant":
            if message.get("function_call"):
                function_name = message["function_call"]["name"]
                fuction_to_call = available_functions[function_name]
                function_args = json.loads(message["function_call"]["arguments"])
                print("function_args: ",function_args)
                print("function_args: ",function_args)
                # print("function_response: ",function_response)

                try:
                    function_response = fuction_to_call(**function_args)
                    if isinstance(function_response, tuple):
                        function_response, should_parse = function_response
                    else:
                        should_parse = True

                    if should_parse:
                        self._history.append(
                            {
                                "role": "function",
                                "name": function_name,
                                "content": json.dumps(function_response),
                            }
                        )
                        return CONTINUE
                    else:
                        return function_response
                except KeyError:
                    return dict(text=f"Error: No such function {function_name}")

            if message["content"] is not None:
                # Simple reply from the AI
                return dict(text=message["content"])
            return message
        return response

    def call_openai_completion(self):
        response = self.determine_function_to_call(functions.genesis)
        return self.parse_response(response)

    def execute_prompt(self, prompt: str):
        self._history.append({"role": "user", "content": prompt})
        return self.call_openai_completion()

    def run(self, text):
        prompt = self._prompt.format(
            context=f"Current time: {datetime.now().isoformat()}", input=text
        )

        # Run query and followup messages till done, limit to max iterations
        response = self.execute_prompt(prompt)
        for iteration in range(MAX_QUERY_ITERS):
            if response is not CONTINUE:
                break
            response = self.call_openai_completion()

        return json.dumps(response)

    __call__ = run

    # Langcorn requirements
    @property
    def input_keys(self):
        return ["input"]

    @property
    def output_keys(self):
        return []

    @property
    def input_key(self):
        return "input"


PROMPT_FORMAT = """Given the context, fulfuill the query below it. Context:
{context}
---
Query: {input}
"""

chain = FunctionCallChain(PROMPT_FORMAT)


def main(text):
    return json.loads(chain(text))
