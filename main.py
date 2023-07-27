import logic

from logger import setup_logger


if __name__ == "__main__":
    setup_logger()

    while True:
        text_input = input("User: ").strip()
        if text_input.lower() == "exit":
            break
        if len(text_input) == 0:
            continue

        output = logic.chain(text_input)

        print("ABOT:", output.pop("output"))
        print("Other:", output)
