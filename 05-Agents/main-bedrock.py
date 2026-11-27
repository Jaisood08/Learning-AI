import json
import os
from typing import Optional
from dotenv import load_dotenv
from openai import OpenAI
import openai
import requests
from pydantic import BaseModel, Field
import time

load_dotenv()

key = os.getenv("BEDROCK_API_KEY")
if not key:
    raise ValueError("API_KEY not found. Check your .env file.")

client = OpenAI(
    api_key=key,
    base_url="https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1"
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
            model="deepseek.v3.2",
            reasoning_effort="low",
            response_format=WeatherInput,
            messages=messages,
            max_tokens=300,
            temperature=0,
        )
        return response.choices[0].message

    except openai.BadRequestError as e:
        print("400 body:", e.response.text)
    except openai.RateLimitError as e:
        print("429 body:", e.response.text)



def auto_cot():
    question = input("Ask anything: ")
    messages.append({"role": "user", "content": question})

    log = []  # one entry per step: {"step", "content", "llm_s", "tool_s"}
    total_start = time.perf_counter()

    for i in range(1, 21):
        # ---- LLM call timing ----
        t0 = time.perf_counter()
        ans = caller(messages, isJson=True)
        llm_s = time.perf_counter() - t0

        if ans is None:  # caller() returns None on 400/429
            print(" ❌ LLM call failed, stopping")
            break

        data = ans.parsed
        raw = ans.content
        messages.append({"role": "assistant", "content": raw})

        tool_s = 0.0
        entry = {"n": i, "step": data.step, "content": data.content,
                 "llm_s": llm_s, "tool_s": 0.0}

        if data.step == "START":
            print(f" 🔥 {data.content}   [llm {llm_s:.2f}s]")

        elif data.step == "PLAN":
            print(f" 🧠 {data.content}   [llm {llm_s:.2f}s]")

        elif data.step == "TOOL":
            tool_to_call = data.tool
            tool_input = data.input
            print(f" 🛠️ {tool_to_call}({tool_input})   [llm {llm_s:.2f}s]")

            # ---- tool call timing ----
            t1 = time.perf_counter()
            tool_res = available_tools[tool_to_call](tool_input)
            tool_s = time.perf_counter() - t1
            print(f" 🛠️ {tool_res}   [tool {tool_s:.2f}s]")

            entry["content"] = f"{tool_to_call}({tool_input}) -> {tool_res}"
            entry["tool_s"] = tool_s

            messages.append({"role": "developer", "content": json.dumps({
                "step": "OBSERVE",
                "tool": tool_to_call,
                "output": tool_res,
            })})

        elif data.step == "OUTPUT":
            print(f"## FINAL ##   [llm {llm_s:.2f}s]")
            print(data.content)
            log.append(entry)
            break

        log.append(entry)
        messages.append({"role": "user", "content": "Continue with the next step."})

    total_s = time.perf_counter() - total_start

    # ---- end-of-run summary ----
    print("\n" + "=" * 70)
    print("CHAIN OF THOUGHT SUMMARY")
    print("=" * 70)
    icons = {"START": "🔥", "PLAN": "🧠", "TOOL": "🛠️", "OUTPUT": "✅"}
    for e in log:
        print(f"{e['n']:>2}. {icons.get(e['step'], '•')} {e['step']:<7} "
              f"llm {e['llm_s']:5.2f}s  tool {e['tool_s']:5.2f}s | {e['content']}")

    llm_total = sum(e["llm_s"] for e in log)
    tool_total = sum(e["tool_s"] for e in log)
    print("-" * 70)
    print(f"Steps: {len(log)} | LLM total: {llm_total:.2f}s | "
          f"Tool total: {tool_total:.2f}s | Wall clock: {total_s:.2f}s")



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


# OUTPUT: 1
# Ask anything: teprature of ganganagar
#  🧠 The user is asking about the temperature of Ganganagar. This seems to be a city name, likely referring to Sri Ganganagar in Rajasthan, India. I need to get the weather information for this city.   [llm 2.12s]
#  🧠 I have a tool available called get_weather that can provide weather information for a given city. I should use this tool to fetch the temperature for Ganganagar.   [llm 1.41s]
#  🛠️ get_weather(Ganganagar)   [llm 2.13s]
# calls https://wttr.in/ganganagar?format=%C+%t
#  🛠️ The weather in ganganagar is Smoky haze +15°C   [tool 0.73s]
#  🧠 I have received the weather information from the tool. The output indicates the temperature in Ganganagar is 15°C with smoky haze conditions. I should now formulate a clear and concise response for the user.   [llm 9.52s]
# ## FINAL ##   [llm 4.40s]
# The current temperature in Ganganagar is 15°C with smoky haze conditions.

# ======================================================================
# CHAIN OF THOUGHT SUMMARY
# ======================================================================
#  1. 🧠 PLAN    llm  2.12s  tool  0.00s | The user is asking about the temperature of Ganganagar. This seems to be a city name, likely referring to Sri Ganganagar in Rajasthan, India. I need to get the weather information for this city.
#  2. 🧠 PLAN    llm  1.41s  tool  0.00s | I have a tool available called get_weather that can provide weather information for a given city. I should usethis tool to fetch the temperature for Ganganagar.
#  3. 🛠️ TOOL    llm  2.13s  tool  0.73s | get_weather(Ganganagar) -> The weather in ganganagar is Smoky haze +15°C
#  4. 🧠 PLAN    llm  9.52s  tool  0.00s | I have received the weather information from the tool. The output indicates the temperature in Ganganagar is 15°C with smoky haze conditions. I should now formulate a clear and concise response for the user.
#  5. ✅ OUTPUT  llm  4.40s  tool  0.00s | The current temperature in Ganganagar is 15°C with smoky haze conditions.
# ----------------------------------------------------------------------
# Steps: 5 | LLM total: 19.58s | Tool total: 0.73s | Wall clock: 20.31s



# OUTPUT: 2
# Ask anything: temrature of a tree in northen hemispher 
#  🧠 The user is asking about the temperature of a tree in the northern hemisphere. This is an unusual query because trees don't have a single temperature; their temperature varies based on environment, season, time of day, and location.   [llm 2.22s]
#  🧠 I need to clarify that trees are living organisms whose temperature is influenced by ambient conditions. I should explain that tree temperature is not a fixed value but depends on air temperature, sunlight, wind, and other factors.   [llm 2.03s]
#  🧠 I can provide general information: in the northern hemisphere, tree temperatures typically range with the ambient air temperature, which varies widely from below freezing in winter to over 30°C in summer, depending on the specific region.   [llm 2.47s]
#  🧠 I should also note that tree bark and leaves can be warmer or cooler than the air due to solar radiation or evaporative cooling. The output should be informative and address the user's likely intent.   [llm 2.05s]
# ## FINAL ##   [llm 2.52s]
# Trees do not have a single fixed temperature. Their temperature varies with the surrounding environment. In the northern hemisphere, a tree's temperature will generally match the local air temperature, which can range from well below 0°C in winter to over 30°C in summer, depending on the specific location and time of year. Factors like sunlight exposure, wind, and humidity also cause parts of the tree (like bark or leaves) to be warmer or cooler than the air.

# ======================================================================
# CHAIN OF THOUGHT SUMMARY
# ======================================================================
#  1. 🧠 PLAN    llm  2.22s  tool  0.00s | The user is asking about the temperature of a tree in the northern hemisphere. This is an unusual query because trees don't have a single temperature; their temperature varies based on environment, season, time of day, and location.
#  2. 🧠 PLAN    llm  2.03s  tool  0.00s | I need to clarify that trees are living organisms whose temperature is influenced by ambient conditions. I should explain that tree temperature is not a fixed value but depends on air temperature, sunlight, wind, and other factors.
#  3. 🧠 PLAN    llm  2.47s  tool  0.00s | I can provide general information: in the northern hemisphere, tree temperatures typically range with the ambient air temperature, which varies widely from below freezing in winter to over 30°C in summer, depending on the specific region.
#  4. 🧠 PLAN    llm  2.05s  tool  0.00s | I should also note that tree bark and leaves can be warmer or cooler than the air due to solar radiation or evaporative cooling. The output should be informative and address the user's likely intent.
#  5. ✅ OUTPUT  llm  2.52s  tool  0.00s | Trees do not have a single fixed temperature. Their temperature varies with the surrounding environment. In the northern hemisphere, a tree's temperature will generally match the local air temperature, which can range from well below 0°C in winter to over 30°C in summer, depending on the specific location and time of year. Factors like sunlight exposure, wind, and humidity also cause parts of the tree (like bark or leaves) to be warmer or cooler than the air.
# ----------------------------------------------------------------------
# Steps: 5 | LLM total: 11.28s | Tool total: 0.00s | Wall clock: 11.28s