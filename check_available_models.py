#!/usr/bin/env python3
"""
检查 litellm proxy 里可用的模型列表
"""
import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

api_base = os.getenv("LITELLM_PROXY_API_BASE", "").strip()
api_key = os.getenv("LITELLM_PROXY_API_KEY", "").strip()

if not api_base or not api_key:
    print("请设置 LITELLM_PROXY_API_BASE 和 LITELLM_PROXY_API_KEY")
    exit(1)

client = OpenAI(api_key=api_key, base_url=api_base)

try:
    models = client.models.list()
    print("可用的模型列表：")
    print("=" * 60)
    for model in models.data:
        print(f"  - {model.id}")
    print("=" * 60)
    print(f"\n共 {len(models.data)} 个模型")
    
    # 查找包含 claude 的模型
    claude_models = [m.id for m in models.data if "claude" in m.id.lower()]
    if claude_models:
        print("\n包含 'claude' 的模型：")
        for m in claude_models:
            print(f"  - {m}")
except Exception as e:
    print(f"获取模型列表失败: {e}")
    import traceback
    traceback.print_exc()
