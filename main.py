
import logic


if __name__ == "__main__":
    while True:
        text_input = input("User: ").strip()
        if text_input.lower() == "exit":
            break
        if len(text_input) == 0:
            continue

        output = logic.main(text_input)

        if 'text' in output:
            print("ABOT:", output['text'])
        else:
            print("ABOT:", output)
