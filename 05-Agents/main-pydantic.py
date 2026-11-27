import json
import os
from typing import Optional
from dotenv import load_dotenv
from openai import OpenAI
import openai
import requests
from pydantic import BaseModel, Field

load_dotenv()

key = os.getenv("API_KEY")
if not key:
    raise ValueError("API_KEY not found. Check your .env file.")

client = OpenAI(
    api_key=key,
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
)


def get_weather(city: str):
    url = f"https://wttr.in/{city.lower()}?format=%C+%t"
    res = requests.get(url)
    print(f"calls {url}")

    if(res.status_code==200):
        return f"The weather in {city.lower()} is {res.text}"
    else:
        return "something went wrong"
    

available_tools = {
    "get_weather": get_weather
}

SYSTEM_PROMPT = """
You are an expert AI assistant in resolving user queries using chain of thought.
You work on START, PLAN and OUTPUT steps.
You need to first PLAN what needs to be done. The PLAN can be multiple steps.
Once you think enough PLAN has been done, finally you can give an OUTPUT.
You can also call a tool if required from a list of available tools 
for every tool call wait for the observe step 

Rules:
- Strictly follow the given JSON output format.
- Only run one step at a time.
- The sequence of steps is START (where user gives an input), PLAN (that can be multiple times) and finally OUTPUT (which is going to be displayed to the user).


Output JSON Format:
{ "step": "START" | "PLAN" | "OUTPUT" | "TOOL", 
   "content": "string", 
   "tool": "string" ,
   "input":"string",
   "output":"string" 
}

Available Tools:
 - get_weather(city:str) : Takes the city name as an input string and returns the weather info about the city 


Example 1 :
START: Hey, can you solve 2 + 3 * 5 / 10 ?
PLAN: { "step": "PLAN", "content": "Seems like user is interested in a math problem" }
PLAN: { "step": "PLAN", "content": "Looking at the problem, we should solve this using the BODMAS method" }
PLAN: { "step": "PLAN", "content": "Yes, the BODMAS is the correct thing to be done here" }
PLAN: { "step": "PLAN", "content": "First, we must multiply 3 * 5 which is 15" }
PLAN: { "step": "PLAN", "content": "Now the new equation is 2 + 15 / 10" }
PLAN: { "step": "PLAN", "content": "We must perform the divide, that is 15 / 10 = 1.5" }
PLAN: { "step": "PLAN", "content": "Now the new equation is 2 + 1.5" }
PLAN: { "step": "PLAN", "content": "Finally, let's perform the add: 2 + 1.5 = 3.5" }
PLAN: { "step": "PLAN", "content": "Great, we have solved it and finally are left with 3.5 as the answer" }
OUTPUT: { "step": "OUTPUT", "content": "3.5" }

Example 2 :
START: Hey, What is the weather of delhi ?
PLAN: { "step": "PLAN", "content": "Seems like user is interested in getting the weather of delhi in india" }
PLAN: { "step": "PLAN", "content": "Lets see if we have some tools available from the list of available tools" }
PLAN: { "step": "PLAN", "content": "Great we have a tool for this purpose get_weather" }
PLAN: { "step": "PLAN", "content": "i need to call get_weather tool for delhi as input for city" }
PLAN: { "step": "TOOL", "tool": "get_weather" ,"input": "delhi" }
PLAN: { "step": "OBSERVE", "tool": "get_weather" , "output": "The temperature of delhi is cloudy 20 celsius"}
PLAN: { "step": "PLAN", "content": "Great i got the weather info about delhi" }
OUTPUT: { "step": "OUTPUT", "content": "The current weather in delhi is 20 degree celsius and cloudy" }
"""


class WeatherInput(BaseModel):
    step:str = Field(...,description='Defining a step id Eg:  "START" | "PLAN" | "OUTPUT" | "TOOL"')
    content: Optional[str] = Field(..., description="Definition in natural language ")
    tool: Optional[str] = Field(..., description="Tool id that will be used")
    input: Optional[str] = Field(..., description="input parameter for the tool")


messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
]


def caller(messages, isJson=False):
    try:
        response = client.chat.completions.parse(
            model="gemini-3.6-flash",
            reasoning_effort="low",
            response_format=WeatherInput,
            messages=messages,
        )
        return response.choices[0].message

    except openai.BadRequestError as e:
        print("400 body:", e.response.text)
    except openai.RateLimitError as e:
        print("429 body:", e.response.text)



def auto_cot():
    question = input("Ask anything: ")
    messages.append({"role": "user", "content": question})

    for _ in range(20):
        ans = caller(messages, isJson=True)
        data = ans.parsed
        ans = ans.content

        messages.append({"role": "assistant", "content": ans})
        
        if data.step == "START":
            print(" 🔥 ", data.content)

        if data.step  == "PLAN":
            print(" 🧠 ", data.content)

        if data.step  == "TOOL":
            tool_to_call = data.tool
            tool_input = data.input
            print(f" 🛠️ {tool_to_call}({tool_input})")
            tool_res = available_tools[tool_to_call](tool_input)
            print(f" 🛠️ {tool_res}")

            messages.append({"role": "developer", "content": json.dumps(
                {
                    "step":"OBSERVE",
                    "tool":tool_to_call,
                    "output":tool_res
                }
            )})

        if data.step  == "OUTPUT":
            print("## FINAL ##")
            print(data.content)
            break

        messages.append({"role": "user", "content": "Continue with the next step."})




def main():
    userInput = input()
    output = caller(
        [
            {
                "role": "user",
                "content": userInput
            }
        ]
    )
    print("🤖 : ",output)


# main()
# print(get_weather("goa"));

auto_cot()

# Ask anything: what is whether of merut
#  🧠  The user is asking for the weather in Meerut (spelled 'merut'). I will check available tools to fetch weather information.
#  🛠️ get_weather(meerut)
# calls https://wttr.in/meerut?format=%C+%t
#  🛠️ The weather in meerut is Severe smog +16°C
# ## FINAL ##
# The current weather in Meerut is severe smog with a temperature of 16°C.