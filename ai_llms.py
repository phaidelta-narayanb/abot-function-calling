from langchain.chat_models.openai import ChatOpenAI
from langchain.llms import OpenAI

from dotenv import load_dotenv


load_dotenv()


chat_llm = ChatOpenAI(
    model="gpt-4o-mini",
    # model="gpt-3.5-turbo-0613",
)


function_llm = OpenAI(temperature=0.9)
