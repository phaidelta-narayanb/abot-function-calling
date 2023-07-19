import os
import logging
from dotenv import load_dotenv
import openai
from openai.error import ServiceUnavailableError
import json
from datetime import datetime, timezone

from langchain.memory import ConversationBufferWindowMemory


import functions
from var_storage import Storage
from api_request import ChatMessage

# from functions import genesis, get_chart_data, save_report_pdf, get_summary_of_data

LOGGER = logging.getLogger(__name__)

load_dotenv()

openai.api_key = os.getenv("OPENAI_API_KEY")


CONTINUE = object()
"""Indicates a message needs more passes through OpenAI"""

MAX_QUERY_ITERS = 3
"""How many times maximum to keep calling LLM till end is reached"""


available_functions = {
    # "generate_chart_data": functions.generate_chart_data,
    # "display_chart": functions.display_chart,
    # "save_report_pdf": functions.save_report_pdf,
    # "get_summary_of_data": functions.get_summary_of_data,
    "get_sensor_status": functions.get_sensor_status,
    ## "get_sensor_value": functions.get_sensor_value,
    "get_sensor_id": functions.get_sensor_id,
    "get_unit_id": functions.get_unit_id,
    "get_unit_status": functions.get_unit_status,
    "get_units_summary": functions.get_units_summary,
    "get_warehouse_summary": functions.get_warehouse_summary,
    # "get_sensor_list": functions.get_sensor_list,
    # "get_unit_list": functions.get_unit_list

}  


class FunctionCallChain:
    def __init__(self, prompt: str):
        self._prompt = prompt
        self._storage = Storage()
        self.memory = ConversationBufferWindowMemory(
            memory_key="chat_history",
            return_messages=True,
            k=3,
            # human_prefix='user',
            # ai_prefix='assistant'
        )
        self._history = []#self.memory.chat_memory.messages

    def determine_function_to_call(self, functions):
        response = openai.ChatCompletion.create(
            model="gpt-3.5-turbo-0613",
            messages=self._history,
            functions=functions,
            function_call="auto",
        )
        return response

    def parse_response(self, response):
        if response is None:
            return CONTINUE
        message_choice = response["choices"][0]
        message = message_choice["message"]
        # print("response_message", message_choice)
        self._history.append(message)

        if message["role"] == "assistant":
            if message.get("function_call"):
                print(message)
                function_name = message["function_call"]["name"]
                try:
                    function_args = json.loads(message["function_call"]["arguments"])
                except json.decoder.JSONDecodeError:
                    self._history.append(
                        {
                            "role": "function",
                            "name": function_name,
                            "content": "Arguments not in proper JSON format"
                        }
                    )
                    return CONTINUE

                try:
                    fuction_to_call = available_functions[function_name]
                except KeyError:
                    self._history.append(
                        {
                            "role": "function",
                            "name": function_name,
                            "content": "function %s does not exist" % function_name
                        }
                    )
                    return CONTINUE

                try:
                    with self._storage:
                        function_response = fuction_to_call(**function_args)
                except TypeError as e:
                    self._history.append(
                        {
                            "role": "function",
                            "name": function_name,
                            "content": str(e)
                        }
                    )
                    return CONTINUE
                except Exception as e:
                    LOGGER.exception("Query resulted in an error (may be intentional)", exc_info=e)
                    self._history.append(
                        {
                            "role": "function",
                            "name": function_name,
                            "content": json.dumps({"error": str(e)})
                        }
                    )
                    return CONTINUE

                if not isinstance(function_response, ChatMessage):
                    # Pass output back to OpenAI for further processing
                    self._history.append(
                        {
                            "role": "function",
                            "name": function_name,
                            "content": json.dumps(function_response)
                        }
                    )
                    return CONTINUE
                return function_response

            if message["content"] is not None:
                # Simple reply from the AI
                return dict(text=message["content"])
            return message
        return response

    def call_openai_completion(self):
        return self.parse_response(self.determine_function_to_call(functions.genesis))

    def execute_prompt(self, prompt: str):
        self._history.append({"role": "user", "content": prompt})
        return self.call_openai_completion()

    def _run(self, text):
        if isinstance(text, dict):
            text = text['input']
        # self._history = []
        prompt = self._prompt.format(
            context=f"Current time: {datetime.now(tz=timezone.utc).isoformat()}",
            input=text
        )

        # Run query and followup messages till done, limit to max iterations
        try:
            response = self.execute_prompt(prompt)
            for iteration in range(MAX_QUERY_ITERS):
                if response is not CONTINUE:
                    break
                response = self.call_openai_completion()
        except Exception as e:
            return ChatMessage(text="An error occured processing the request:\n> {}\n\nPlease report this issue to the PhAIdelta admin.".format(str(e)))
        self._history = self._history[-5:]
        
        if isinstance(response, ChatMessage):
            return response
        return ChatMessage.parse_obj(response)

    def run(self, text):
        return self._run(text).json()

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


PROMPT_FORMAT = """Given the context, fulfill the query below it. Use markdown for output. Give concise, point-wise answer (points starting with -). Don't be descriptive, only provide requested information. Data with timestamp will be in UTC if not specified, convert it to IST.
Example:
(for sensor) Query: get me status and last value of verna w1 b2 ff b Humidity
- Name: B2_FF_1_rh
- Status: NORMAL
- Last value: 47.69% at 2023-07-17 16:58 IST

Query: what is the rh status in b3 ac
- Name: B3_AC_1_rh
  - Status: NORMAL
  - Last value: 47.69% at 2023-07-17 16:58 IST
- Name: B3_AC_2_rh
  - Status: NORMAL
  - Last value: 59.69% at 2023-07-17 16:58 IST

(for unit) Query: b1 cipla status
Status: NORMAL

---
Context:
{context}
---
Query: {input}
"""

chain = FunctionCallChain(PROMPT_FORMAT)
