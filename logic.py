import os
import logging
from dotenv import load_dotenv
import openai
from openai.error import ServiceUnavailableError
import json
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List, Union, Callable, Tuple

from pydantic import Extra, Field, root_validator, ValidationError

from langchain.chat_models.base import BaseChatModel
from langchain.chat_models.openai import ChatOpenAI
from langchain.memory import ConversationBufferWindowMemory
from langchain.chains import ConversationChain
from langchain.prompts import (
    PromptTemplate,
    ChatPromptTemplate,
    MessagesPlaceholder,
    SystemMessagePromptTemplate,
    HumanMessagePromptTemplate,
)
from langchain.schema import LLMResult, ChatGeneration
from langchain.schema.messages import (
    HumanMessage,
    AIMessage,
    FunctionMessage,
    SystemMessage,
)
from langchain.callbacks.manager import CallbackManagerForChainRun


from functions import Function, genesis
from var_storage import Storage
from api_request import ChatMessage


logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)

# from functions import genesis, get_chart_data, save_report_pdf, get_summary_of_data

LOGGER = logging.getLogger(__name__)

load_dotenv()

openai.api_key = os.getenv("OPENAI_API_KEY")


CONTINUE = object()
"""Indicates a message needs more passes through the LLM"""

MAX_QUERY_ITERS = 5
"""How many times maximum to keep calling LLM till end is reached"""

CHAT_HISTORY_WINDOW_SIZE = 6
"""How many 'Human' and 'AI' messages to keep for context """

MAX_CHARACTERS_IN_BAD_TEXT = 500

functions = Function()

available_functions = {
    "get_sensor_report_chart": functions.get_sensor_report_chart,
    "download_report_as_format": functions.download_report_as_format,
    "get_summary_of_data": functions.get_summary_of_data,
    "get_sensor_status": functions.get_sensor_status,
    "get_sensor_id": functions.get_sensor_id,
    "get_unit_id": functions.get_unit_id,
    "get_unit_status": functions.get_unit_status,
    "get_units_summary": functions.get_units_summary,
    "get_warehouse_summary": functions.get_warehouse_summary,
    "get_sensor_list": functions.get_sensor_list,
    # "get_unit_list": functions.get_unit_list
}


class FunctionCallChain(ConversationChain):
    _storage: Storage = Storage()

    input_key: str = "input"
    output_key: str = "output"
    functions_map: Dict[str, Callable[[], Union[ChatMessage, Any]]]

    def _call(
        self,
        inputs: Dict[str, Any],
        run_manager: Optional[CallbackManagerForChainRun] = None,
    ) -> Dict[str, str]:
        result = ChatMessage()
        intermediate_messages = []
        parsed_result = None

        LOGGER.info("User message: %s", str(inputs.get(self.input_key)))

        try:
            for iteration in range(MAX_QUERY_ITERS):
                LOGGER.info("Going through iteration %d", iteration)

                # Run LLM with all messages
                llm_result = self.execute_user_prompt(
                    inputs, intermediate_messages, run_manager=run_manager
                )

                # Parse result and generate an output, or a CONTINUE to go through the loop again
                parsed_result = self.create_output(llm_result, intermediate_messages)

                if parsed_result is not CONTINUE:
                    result = parsed_result
                    break

                if parsed_result is None:
                    LOGGER.warning(
                        "The user prompt '%s' resulted in incorrect AI response.\nResponse:\n%s\n----",
                        llm_result.json(),
                    )
                    break
            # Did the function return CONTINUE even after finishing the loop?
            else:
                if parsed_result == CONTINUE:
                    raise TimeoutError(
                        "Stuck in loop for too many iterations (couldn't get result within %d iterations)"
                        % MAX_QUERY_ITERS
                    )
        except Exception as e:
            LOGGER.exception("Uncaught exception when running user prompt:", exc_info=e)
            result = ChatMessage(
                text="An error occured processing the request:\n> {}: {}\n\nPlease report this issue to the PhAIdelta admin.".format(
                    type(e).__name__, str(e)
                )
            )

        if not isinstance(result, ChatMessage):
            try:
                result = ChatMessage.parse_obj(result)
            except (ValidationError, Exception):
                result = ChatMessage(text=str(result)[:MAX_CHARACTERS_IN_BAD_TEXT])

        extra_output_dict = result.dict(exclude={"text"})
        return {self.output_key: result.text, **extra_output_dict}

    @property
    def output_keys(self) -> List[str]:
        """Will always return text key.

        :meta private:
        """
        keys = [self.output_key] + list(ChatMessage.__fields__.keys() - set(["text"]))
        return keys

    def execute_user_prompt(
        self,
        user_input: Dict[str, Any],
        intermediate_messages: List,
        run_manager: Optional[CallbackManagerForChainRun] = None,
    ):
        # if user_input.get(self.memory.memory_variables[0]) is not None:
        #     # Extend with intermediary chat messages
        #     user_input_without_memory = {**user_input}
        #     user_input_without_memory.pop(self.memory.memory_variables[0])
        #     user_input = {
        #         **user_input_without_memory,
        #         self.memory.memory_variables[0]: user_input[self.memory.memory_variables[0]] + intermediate_messages
        #     }
        LOGGER.debug("Execute user message input: %s", str(user_input))
        prompt_text = [
            self.prompt.format_prompt(**user_input)
        ]  # Prompt messages for "input" key
        prompt_text[0].messages.extend(intermediate_messages)
        LOGGER.info("Prompt input: %s", prompt_text)
        return self.llm.generate_prompt(
            prompt_text,
            callbacks=run_manager.get_child() if run_manager else None,
            **self.llm_kwargs,
        )

    def create_output(
        self, llm_result: LLMResult, intermediate_messages: List
    ) -> ChatMessage:
        """Create outputs from response."""
        response_generation: ChatGeneration = llm_result.flatten()[0].generations[0][0]
        response_message = response_generation.message
        if isinstance(response_message, AIMessage):
            fn_call = response_message.additional_kwargs.get("function_call")
            if fn_call:
                LOGGER.info(f"Function call: {fn_call}")

                function_name = fn_call["name"]
                try:
                    function_args = json.loads(fn_call["arguments"])
                except json.decoder.JSONDecodeError:
                    LOGGER.warning(
                        "GPT provided arguments to function %s, which are not in proper JSON format: %s",
                        function_name,
                        str(fn_call["arguments"]),
                    )
                    intermediate_messages.append(
                        FunctionMessage(
                            name=function_name,
                            content="Arguments not in proper JSON format",
                        )
                    )
                    return CONTINUE

                try:
                    fuction_to_call = self.functions_map[function_name]
                except KeyError:
                    LOGGER.warning(
                        "GPT tried to call function %s, which does not exist",
                        function_name,
                    )
                    intermediate_messages.append(
                        FunctionMessage(
                            name=function_name,
                            content="function %s does not exist" % function_name,
                        )
                    )
                    return CONTINUE

                try:
                    with self._storage:
                        function_response = fuction_to_call(**function_args)
                except TypeError as e:
                    LOGGER.warning(
                        "GPT called function %s with incorrect arguments: %s",
                        function_name,
                        str(function_args),
                        exc_info=e,
                    )
                    intermediate_messages.append(
                        FunctionMessage(
                            name=function_name, content=json.dumps({"error": str(e)})
                        )
                    )
                    return CONTINUE
                except Exception as e:
                    LOGGER.exception(
                        "Query resulted in an error (may be intentional)", exc_info=e
                    )
                    intermediate_messages.append(
                        FunctionMessage(
                            name=function_name, content=json.dumps({"error": str(e)})
                        )
                    )
                    return CONTINUE

                if not isinstance(function_response, ChatMessage):
                    # Pass output back to OpenAI for further processing
                    intermediate_messages.append(
                        FunctionMessage(
                            name=function_name, content=json.dumps(function_response)
                        )
                    )
                    return CONTINUE
                return function_response
            if (
                response_message.content is not None
                or len(response_message.content) > 0
            ):
                # Simple reply from the AI
                LOGGER.info("GPT direct reply: %s", response_message.content)
                return ChatMessage(text=response_message.content)
            return response_message


# ===================================================
# # Begin main Application Logic
# ===================================================


# Context helpers


def _get_time():
    return datetime.now(tz=timezone.utc).isoformat()


PROMPT_FORMAT = ChatPromptTemplate.from_messages(
    [
        SystemMessagePromptTemplate(
            prompt=PromptTemplate.from_template(
                """Given the context, fulfill the query below it. Use markdown for output. Give concise, point-wise answer (points starting with -). Don't be descriptive, only provide requested information. Data with timestamp will be in UTC if not specified, convert it to IST. If an error occurs in function, ask user to clarify if needed. If information is not found, say it is not available.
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
Current time: {current_time}
"Location" is same as "Warehouse"
Use "RH" as parameter when "humidity" is needed.
""",
                template_format="f-string",
                partial_variables={"current_time": _get_time},
            )
        ),
        MessagesPlaceholder(variable_name="chat_history"),
        HumanMessagePromptTemplate.from_template("{input}"),
    ]
)


_conv_memory = ConversationBufferWindowMemory(
    memory_key="chat_history",
    return_messages=True,
    k=CHAT_HISTORY_WINDOW_SIZE,
    output_key="output",
)

# Declare chain

chain = FunctionCallChain(
    llm=ChatOpenAI(
        model="gpt-3.5-turbo-0613",
    ),
    memory=_conv_memory,
    prompt=PROMPT_FORMAT,
    llm_kwargs=dict(functions=genesis, function_call="auto"),
    functions_map=available_functions,
)
