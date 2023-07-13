
import logic


if __name__ == "__main__":
    while True:
        text_input = input("User : ")
        if text_input.strip().lower() == 'exit': 
            break
        else:
            print("ABOT:", logic.main(text_input))
