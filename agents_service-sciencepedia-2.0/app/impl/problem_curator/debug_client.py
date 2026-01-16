import litellm


def deepseek_client():
    response = litellm.completion(
        model="volcengine/deepseek-r1-250528",
        messages=[
            {"role": "system", "content": "你是一个精通数据分析的助手。"},
            {"role": "user", "content": "帮我分析一下用户留存率下降的原因。"}
        ],  
    )
    print(response.choices[0].message.reasoning_content)
    return 


def gemini_client():
    response = litellm.completion(
        model="openrouter/google/gemini-2.5-pro-preview",
        messages=[
            {"role": "system", "content": "你是一个精通数据分析的助手。"},
            {"role": "user", "content": "帮我分析一下用户留存率下降的原因。"}
        ],
    )

    print(response)

    # full_response_content = ""
    # for chunk in response:
    #     if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
    #         content_part = chunk.choices[0].delta.content
    #         full_response_content += content_part
    #         print(content_part, end="", flush=True)
        
    #     elif chunk.choices and chunk.choices[0].finish_reason:
    #         pass

    # print("\n\n--- Full Accumulated Response ---")
    # print(full_response_content)
    return 

def openai_client():
    response = litellm.completion(
        model="openai/o4-mini",
        messages=[
            {"role": "system", "content": "你是一个精通数据分析的助手。"},
            {"role": "user", "content": "帮我分析一下用户留存率下降的原因。"}
        ],
        stream=False,
    )

    print(response)
    return 


def dp_o4_mini():
    litellm.api_base = "http://localhost:8004/v1"
    litellm.api_key = "dummy-key" 

    response = litellm.completion(
        model="custom/o4-mini",
        messages=[
            {"role": "system", "content": "你是一个精通数据分析的助手。"},
            {"role": "user", "content": "帮我分析一下用户留存率下降的原因。"}
        ],
    )

    print(response)
    return 

def dp_gemini():
    litellm.api_base = "http://localhost:8004/gemini"
    litellm.api_key = "dummy-key" 

    response = litellm.completion(
        model="custom/o4-mini", # doing this to make the request compatible with open AI format
        messages=[
            {"role": "system", "content": "你是一个精通数据分析的助手。"},
            {"role": "user", "content": "帮我分析一下用户留存率下降的原因。"}
        ]
    )


    print(response)
    return 


if __name__ == "__main__":
    # litellm._turn_on_debug()
    # openai_client()
    # dp_o4_mini()
    # dp_gemini()
    # deepseek_client()
    dp_gemini()
