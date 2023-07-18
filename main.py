
import logging
logging.basicConfig(level=logging.INFO)

import logic


if __name__ == "__main__":
    while True:
        text_input = input("User: ").strip()
        if text_input.lower() == "exit":
            break
        if len(text_input) == 0:
            continue

        output = logic.chain._run(text_input)

        if output.text:
            print("ABOT:", output.text)
        else:
            print("ABOT:", output)
