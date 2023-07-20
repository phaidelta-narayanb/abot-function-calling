

import json
import logging
logging.basicConfig(level=logging.INFO)

import logic
from api_request import ChatMessage


if __name__ == "__main__":
    while True:
        text_input = input("User: ").strip()
        if text_input.lower() == "exit":
            break
        if len(text_input) == 0:
            continue

        output = logic.chain(text_input)
        msg = ChatMessage.parse_obj(json.loads(output['output']))

        if msg.text:
            print("ABOT:", msg.text)
        else:
            print("ABOT:", msg)
