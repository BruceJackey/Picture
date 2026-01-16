import argparse
import json
import asyncio
import os
import re
from fastmcp import Client
from problem_curator.llm_config import create_default_config
from problem_curator.utils import load_config, normalized_name

# DeepWiki MCP 服务器的 Streamable HTTP 端点
DEEPWIKI_URL = "https://mcp.deepwiki.com/mcp"
DEFAULT_MODEL_PROVIDER = "gpugeek"
DEFAULT_MODEL = "gemini-3-pro"

system_prompt = """
You are a professional learning path planning expert.
Your task is to **enumerate $n$ categories of tasks that the package $Package$ is proficient at performing in the scope of $Subject$**.
The description must be broad enough to cover a coherent series of related, specific tasks of the package.
And topics must be highly diverse and collectively aim to maximally cover the core capabilities of the package within the entire range of the subject.

# Core Input Parameters
* **Package Name (Package):** {e.g., dolfinx}
* **Subject Name (Subject):** {e.g., dolfinx_Coding_practice}
* **Number of Topics ($n$):** {n, the required number of Topics}
---

# Topic Generation Guidelines

1.  **Quantity Requirement:** You must strictly provide **$n$** Topics.

2.  **Negative Constraints (Excluded):** The Topic must **not** involve:
    * Large-scale/High-throughput computing (e.g., high-throughput screening, full cluster job submission).** Topics must be solvable with modest computational resources.
    * Mandatory external database queries or internet access for core functionality** (e.g., fetching data directly from Materials Project API).
---

# Final Output Format

Strictly output the result in the following JSON format. Do not include any additional explanatory text:

```json
{
  "Topic_List": [
    "{Topic 1}",
    "{Topic 2}",
    // ... up to the $n$-th Topic
  ]
}
```
"""
def extract_topics_from_answer(answer: str):
    pattern = r'```json\s*(.*?)\s*```'
    result = re.search(pattern, answer, re.DOTALL).group(1).strip()
    topics = json.loads(result)["Topic_List"]
    return topics

def get_repo_name(url: str) -> str:
    match = re.search(r'github\.com/([^/]+/[^/]+)', url)
    if match:
        return match.group(1)
    raise ValueError(f"无法从 URL 中提取 repoName: {url}")

async def call_deepwiki_mcp(repo_url: str, package_name: str, subject_name: str, n: int, extra_instruction: str):
    user_requirements = {
        "Package": package_name,
        "Subject": subject_name,
        "n": n,
        "extra_instruction": extra_instruction,
    }
    try:
        REPO_NAME = get_repo_name(repo_url)
    except ValueError as e:
        print(f"致命错误: {e}")
        return None
    
    try:
        async with Client(DEEPWIKI_URL) as client:
            
            question_result = await client.call_tool(
                name="ask_question",
                arguments={
                    "repoName": REPO_NAME,
                    "question": str([
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_requirements},
                    ])
                }
            )
            print("question_result", question_result)
            topics = extract_topics_from_answer(question_result.content[0].text)
            print("提取的主题列表：", topics)
            return topics
    except Exception as e:
        print(f"调用接口时发生错误: {e}")
        return None

def call_model(
    config_path,
    package_name,
    subject_name,
    n=10,
    extra_instruction="",
):
    """
    调用模型并返回回答
    """
    config = create_default_config(config_path)

    model = config.topic_model
    user_requirements = {
        "Package": package_name,
        "Subject": subject_name,
        "n": n,
        "extra_instruction": extra_instruction,
    }
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_requirements},
    ]
    print("调用模型，消息内容：", messages)

    response = model.llm_client.completion(
        messages=messages,
        model=model.model,
        tools=[],
        **model._additional_args
    )
    return response["choices"][0]["message"]["content"]

def generate_topics(
    config_path,
    package_name,
    subject_name,
    n=10,
    extra_instruction="",
    repo_url="",
):
    """
    先调用 deepwiki mcp，失败后调用默认模型生成主题列表
    """
    try:
        with open(config_path, "r") as f:
            model_config = json.load(f)
        agent_config = model_config.get("agent", {})
        if repo_url:
            topics = asyncio.run(call_deepwiki_mcp(
                repo_url=repo_url,
                package_name=package_name,
                subject_name=subject_name,
                n=n,
                extra_instruction=extra_instruction,
            ))
            if topics is None:
                raise ValueError("通过 DeepWiki MCP 获取主题列表失败。")
            else:
                print("成功通过 DeepWiki MCP 获取主题列表。")
                return topics
    except Exception as e:
        print(f"{e}改为使用默认兜底模型生成主题列表。")
    answer = call_model(
        config_path=config_path,
        package_name=package_name,
        subject_name=subject_name,
        n=n,
        extra_instruction=extra_instruction,
    )
    topics = extract_topics_from_answer(answer)
    return topics

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Topic Generator")
    parser.add_argument(
        '-m', '--model',
        type=str,
        help='Path to the model configuration file.'
    )
    parser.add_argument(
        '-t', '--tool',
        type=str,
        help='Tool name'
    )
    parser.add_argument(
        '-s', '--subject',
        type=str,
        help='Subject name'
    )
    parser.add_argument(
        '-n',
        type=int,
        default=10,
        help='Number of topics'
    )
    parser.add_argument(
        '-r', '--requirement',
        type=str,
        default="",
        help='Extra instruction'
    )
    parser.add_argument(
        '-repo', '--repo_url',
        type=str,
        default="",
        help='GitHub repository URL'
    )

    args = parser.parse_args()
    topics = generate_topics(
        config_path=args.model,
        package_name=args.tool,
        subject_name=args.subject,
        n=args.n,
        extra_instruction=args.requirement,
        repo_url=args.repo_url,
    )
    print("模型回答：\n", topics)
    model_config = load_config(args.model)
    subject = normalized_name(args.subject)
    data_path = model_config["data_path"]
    os.makedirs(f"{data_path}/{subject}", exist_ok=True)
    with open(f"{data_path}/{subject}/topics.json", "w") as f:
        json.dump(topics, f, indent=4)
