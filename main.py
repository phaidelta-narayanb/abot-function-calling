import logic

import logging

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)


if __name__ == "__main__":
    while True:
        text_input = input("User: ").strip()
        if text_input.lower() == "exit":
            break
        if len(text_input) == 0:
            continue

        output = logic.chain(text_input)
        # msg = ChatMessage.parse_obj(json.loads(output['output']))

        print("ABOT:", output.pop("output"))
        print("Other:", output)
