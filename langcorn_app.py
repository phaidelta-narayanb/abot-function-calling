from fastapi import FastAPI, Depends
from uvicorn.importer import import_from_string

from pydantic import BaseModel
from typing import Dict, Any, Optional, List

from fastapi import HTTPException, Request
from langchain.schema import messages_from_dict, messages_to_dict
from langchain.chains.base import Chain

from langcorn.server.api import (
    set_openai_key,
    derive_class,
    authenticate_or_401,
    Memory,
)

import logging

from logger import setup_logger

setup_logger()


LOGGER = logging.getLogger(__name__)


class LangResponse(BaseModel):
    output: Dict[str, Any]
    error: Optional[str]
    memory: List[Memory]


def _derive_fields(language_app):
    if hasattr(language_app, "input_variables"):
        return language_app.input_variables, language_app.output_variables
    return [
        x
        for x in language_app.input_keys
        if x not in language_app.memory.memory_variables
    ], language_app.output_keys


def _make_handler(request_cls, chain: Chain):
    async def handler(request: request_cls, http_request: Request):
        llm_api_key = http_request.headers.get("x-llm-api-key")
        try:
            api_key = set_openai_key(llm_api_key)
            run_params = request.dict()
            memory = run_params.pop("memory", [])
            if chain.memory and memory:
                chain.memory.chat_memory.messages = messages_from_dict(memory)
            output: Dict = chain(run_params)
            memory = (
                []
                if not chain.memory
                else messages_to_dict(chain.memory.chat_memory.messages)
            )
        except Exception as e:
            LOGGER.exception("Exception occurred handling the request:")
            raise HTTPException(status_code=500, detail=dict(error=str(e)))
        finally:
            set_openai_key(api_key)

        if output.get(chain.input_keys[0]):
            output.pop(chain.input_keys[0])

        if chain.memory and len(chain.memory.memory_variables) > 0:
            if output.get(chain.memory.memory_variables[0]):
                output.pop(chain.memory.memory_variables[0])

        return LangResponse(output=output, memory=memory)

    return handler


def create_service(*lc_apps: str, auth_token: str = "", app: FastAPI = None):
    LOGGER.info("Creating service")
    app = app or FastAPI()
    endpoints = ["/docs"]

    _authenticate_or_401 = Depends(authenticate_or_401(auth_token=auth_token))

    for lang_app in lc_apps:
        chain: Chain = import_from_string(lang_app)
        inn, out = _derive_fields(chain)
        LOGGER.debug(f"inputs:{inn=}")
        LOGGER.info(f"{lang_app=}:{chain.__class__.__name__}({inn})")
        endpoint_prefix = lang_app.replace(":", ".")
        cls_name = "".join([c.capitalize() for c in endpoint_prefix.split(".")])
        request_cls = derive_class(cls_name, inn, add_memory=chain.memory)
        LOGGER.debug(f"{request_cls=}")

        endpoints.append(f"/{endpoint_prefix}/run")
        # avoid hoisting issues with handler(request)
        app.post(
            f"/{endpoint_prefix}/run",
            response_model=LangResponse,
            dependencies=[_authenticate_or_401],
            name=lang_app,
        )(_make_handler(request_cls, chain))

    @app.get("/ht")
    async def health_check():
        return dict(functions=[*lc_apps])

    LOGGER.info("Serving")
    for endpoint in endpoints:
        LOGGER.info(f"Endpoint: {endpoint}")
    return app


app: FastAPI = create_service("logic:chain")
