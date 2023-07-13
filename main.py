import logic

def extract_message(reply):
    return reply['choices'][0]['message']['content']


i=0
while True:
    text_input = input("User : ")
    if text_input.strip().lower() == 'exit': 
        break
    else:
        print("ABOT:", logic.main(text_input))


