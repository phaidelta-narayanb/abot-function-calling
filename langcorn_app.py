
from langcorn import create_service
from fastapi import FastAPI

import logging


LOGGER = logging.getLogger(__name__)


def monkey_patch_langcorn():
    from langcorn.server import api as lcorn_api
    from fastapi import HTTPException, Request
    from langchain.schema import messages_from_dict, messages_to_dict
    from typing import Dict, Any, Optional

    from langcorn.server.api import (
        set_openai_key,
        LangResponse
    )

    class BetterLangResponse(LangResponse):
        output: Dict[str, Any]
        error: Optional[str]


    # Monkey-patching to fix bug of input/output keys (till fix is updated)
    def _derive_fields(language_app):
        if hasattr(language_app, "input_variables"):
            return language_app.input_variables, language_app.output_variables
        return [x for x in language_app.input_keys if x not in language_app.memory.memory_variables], language_app.output_keys


    def _make_handler(request_cls, chain):
        async def handler(request: request_cls, http_request: Request):
            llm_api_key = http_request.headers.get("x-llm-api-key")
            try:
                api_key = set_openai_key(llm_api_key)
                run_params = request.dict()
                memory = run_params.pop("memory", [])
                if chain.memory and memory and memory[0]:
                    chain.memory.chat_memory.messages = messages_from_dict(memory)
                output = chain(run_params)
                memory = (
                    []
                    if not chain.memory
                    else messages_to_dict(chain.memory.chat_memory.messages)
                )
            except Exception as e:
                LOGGER.exception("Exception occured handling the request:")
                raise HTTPException(status_code=500, detail=dict(error=str(e)))
            finally:
                set_openai_key(api_key)

            return BetterLangResponse(output=output, memory=memory)

        return handler

    if not hasattr(lcorn_api, '_is_patched'):
        setattr(lcorn_api, '_is_patched', True)
        setattr(lcorn_api, 'derive_fields', _derive_fields)
        setattr(lcorn_api, 'make_handler', _make_handler)


monkey_patch_langcorn()

app: FastAPI = create_service("logic:chain")

