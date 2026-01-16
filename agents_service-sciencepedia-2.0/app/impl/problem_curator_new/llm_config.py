from google.adk.models.lite_llm import LiteLlm
from dotenv import load_dotenv
import os
import sys
from .utils import load_config
load_dotenv()

SUPPORTED_PROVIDERS = ["openai", "deepseek", "gemini", "azure", "openrouter"]
# "anthropic", "perplexity", "huggingface", "local", "azureopenai", "volcengine"

MODEL_MAPPING = {
    ("openai", "gpt-4o-mini"): "openai/gpt-4o-mini",
    ("openai", "gpt-4o"): "openai/gpt-4o",
    ("openai", "o3-mini"): "openai/o3-mini",
    ("openai", "o3"): "openai/o3",
    ("gemini", "gemini1.5-turbo"): "gemini/gemini1.5-turbo",
    ("gemini", "gemini2.5-pro"): "gemini/gemini-2.5-pro-preview-03-25",
    ("azure", "gpt-4o"): "azure/gpt-4o",
    ("deepseek", "deepseek-reasoner"): "deepseek/deepseek-reasoner",
    ("deepseek", "deepseek-chat"): "deepseek/deepseek-chat",
    ("volcengine", "doubao-seed-1-6-250615"): "volcengine/doubao-seed-1-6-250615",
    ("volcengine", "doubao-seed-1-6-thinking-250615"): "volcengine/doubao-seed-1-6-thinking-250615",
    ("volcengine", "deepseek-r1-250528"): "volcengine/deepseek-r1-250528",
    ("volcengine", "deepseek-v3-1-250821"): "volcengine/deepseek-v3-1-250821",
    ("volcengine", "deepseek-v3-250324"): "volcengine/deepseek-v3-250324",
    ("openrouter", "deepseek-r1-0528"): "openrouter/deepseek/deepseek-r1-0528",
    ("openrouter", "deepseek-v3"): "openrouter/deepseek/deepseek-chat-v3-0324",
    ("openrouter", "gemini-2.5-pro-preview"): "openrouter/google/gemini-2.5-pro-preview",
    ("openrouter", "o3"): "openrouter/openai/o3",
    ("openrouter", "gemini-2.5-flash"): "openrouter/google/gemini-2.5-flash-preview-05-20",
    ("cst", "deepseek-r1:671b-64k"): "deepseek/deepseek-r1:671b-64k",
    ("custom", "o4-mini"): "custom/o4-mini",
    ("custom", "gemini-2.5-pro"): "custom/o4-mini", # do not change this, this is on purpose, not a typo
    ("custom", "gpt-5"): "custom/gpt-5",
    ("deploy", "DeepSeek-R1-671B"): "openai//mnt/kchen/xcai/models/DeepSeek-R1-0528",
    ("deploy", "QwQ-32B"): "openai//mnt/kchen/xcai/models/QwQ-32B",
    ("deploy", "OpenReasoning-Nemotron-32B"): "openai//mnt/kchen/xcai/models/OpenReasoning-Nemotron-32B",
    ("deploy", "Qwen3-235B-A22B"): "openai//mnt/kchen/xcai/models/Qwen3-235B-A22B",
    ("deploy", "Qwen3-235B-A22B-Thinking-2507"): "openai//mnt/kchen/xcai/models/Qwen3-235B-A22B-Thinking-2507",
    ("scnet", "DeepSeek-R1-671B"): "openai/DeepSeek-R1-671B",
    ("bedrock", "claude-3-5-sonnet-20240620"): "bedrock/anthropic.claude-3-5-sonnet-20240620-v1:0",
    ("bedrock", "claude-sonnet-4-5-20250929"): "bedrock/global.anthropic.claude-sonnet-4-5-20250929-v1:0",
    ("bedrock", "claude-opus-4-5-20251101"): "bedrock/global.anthropic.claude-opus-4-5-20251101-v1:0",
    ("litellm_proxy", "claude-sonnet-4"): "litellm_proxy/claude-sonnet-4",
    ("gpugeek", "claude-sonnet-4-5-20250929"): "anthropic/Vendor2/Claude-4.5-Sonnet",
    ("gpugeek", "claude-opus-4-5-20251101"): "anthropic/Vendor2/Claude-4.5-Opus",
    ("azure", "gpt-5"): "azure/gpt-5",
    ("azure", "gpt-5.1"): "azure/gpt-5.1",
    ("azure", "gpt-5.2"): "azure/gpt-5.2",
    ("vertexai", "gemini-2.5-pro"): "vertex_ai/gemini-2.5-pro",
    ("vertexai", "gemini-3-pro"): "vertex_ai/gemini-3-pro-image-preview",
    ("gpugeek", "gemini-2.5-pro"): "openai/Vendor2/Gemini-2.5-Pro",
    ("gpugeek", "gemini-3-pro"): "openai/Vendor2/Gemini-3-Pro",
    ("aliyun", "qwen3-vl-plus"): "dashscope/qwen3-vl-plus",
    ("aliyun", "qwen3-vl-235b-a22b-thinking"): "dashscope/qwen3-vl-235b-a22b-thinking",
    ("aliyun", "qwen-plus"): "dashscope/qwen-plus",
    ("aliyun", "qwen3-max"): "dashscope/qwen3-max",
}

DEFAULT_MODEL = "azure/gpt-4o-mini"


class LLMConfig:
    # This default path is also used in agent.py
    def __init__(self, config_path: str = "problem_curator/configs/model_config.json"):
        config = load_config(config_path)

        agent = config.get("agent", None)
        try:
            planner_model_provider = agent["planner_model_provider"]
            planner_model = agent["planner_model"]
            generator_model_provider = agent["generator_model_provider"]
            generator_model = agent["generator_model"]
            solver_model_provider = agent["solver_model_provider"]
            solver_model = agent["solver_model"]
            assessor_model_provider = agent["assessor_model_provider"]
            assessor_model = agent["assessor_model"]
        except Exception as e:
            sys.exit(f"Invalid agent setup in config file: {e}")

        model_params = {
            "temperature": config.get("temperature", 0.7),
            "top_p": config.get("top_p", 0.95),
            # "top_k": config.get("top_k", 40),
            "max_completion_tokens": config.get("max_completion_tokens"),
            "timeout": config.get("timeout", 600),
            "max_retries": config.get("max_retries", 2)
        }
        model_params_openai = {
            "max_completion_tokens": config.get("max_completion_tokens"),
            "timeout": config.get("timeout", 600),
            "max_retries": config.get("max_retries", 2)
        }
        model_params_volcengine = {
            "temperature": config.get("temperature", 0.7),
            "top_p": config.get("top_p", 0.95),
            "top_k": config.get("top_k", 40),
            "max_completion_tokens": 16384,
            "timeout": config.get("timeout", 600),
            "max_retries": config.get("max_retries", 2)
        }
        model_params_cst = {
            "api_key": os.environ.get("CST_API_KEY"),
            "api_base": "https://uni-api.cstcloud.cn/v1",
            "temperature": config.get("temperature", 0.7),
            "top_p": config.get("top_p", 0.95),
            "top_k": config.get("top_k", 40),
            "max_completion_tokens": config.get("max_completion_tokens"),
            "timeout": config.get("timeout", 600),
            "max_retries": config.get("max_retries", 2)
        }
        model_params_dp_o4 = { # dp o4-mini
            "api_key": "dummy-key",
            "api_base": "http://localhost:8004/v1",
            # "temperature": config.get("temperature", 0.7),
            # "top_p": config.get("top_p", 0.95),
            # "top_k": config.get("top_k", 40),
            "max_completion_tokens": config.get("max_completion_tokens"),
            "timeout": config.get("timeout", 600),
            "max_retries": config.get("max_retries", 2)
        }
        model_params_dp_gpt5 = {
            "api_key": "dummy-key",
            "api_base": "http://localhost:8004/v1",
            "timeout": config.get("timeout", 600),
            "max_retries": config.get("max_retries", 2)
        }
        model_params_dp_gemini = { # dp gemini-2.5
            "api_key": "dummy-key",
            "api_base": "http://localhost:8004/gemini",
            # "temperature": config.get("temperature", 0.7),
            # "top_p": config.get("top_p", 0.95),
            # "top_k": config.get("top_k", 40),
            "max_completion_tokens": config.get("max_completion_tokens"),
            "timeout": config.get("timeout", 600),
            "max_retries": config.get("max_retries", 2)
        }
        model_params_deploy_deepseek_r1 = {
            "api_key": "not-needed",  # vLLM doesn't require a key, but LiteLLM needs a value
            "api_base": "http://localhost:6666/v1", # The base URL for your server
            "max_completion_tokens": config.get("max_completion_tokens"),
            "timeout": config.get("timeout", 600),
            "max_retries": config.get("max_retries", 2)
        }
        # Azure gpt-5 and gpt-5.1 don't support top_p parameter
        model_params_azure_gpt5 = {
            "max_completion_tokens": config.get("max_completion_tokens"),
            "timeout": config.get("timeout", 600),
            "max_retries": config.get("max_retries", 2)
        }
        model_params_claude = {
            "temperature": config.get("temperature", 0.7),
            "max_completion_tokens": config.get("max_completion_tokens"),
            "timeout": config.get("timeout", 600),
            "max_retries": config.get("max_retries", 2)
        }
        model_params_qwen = {
            "temperature": config.get("temperature", 0.7),
            "top_p": config.get("top_p", 0.95),
            "max_completion_tokens": config.get("max_completion_tokens"),
            "timeout": config.get("timeout", 600),
            "max_retries": config.get("max_retries", 2),
            "extra_body": {
                "enable_thinking": True,
            },
        }

        def set_model_config(model_provider, model):
            if model_provider == "openrouter" or model_provider == "openai":
                return model_params_openai
            elif model_provider == "volcengine":
                return model_params_volcengine
            elif model_provider == "cst":
                return model_params_cst
            elif model_provider == "custom" and model == "gemini-2.5-pro":
                return model_params_dp_gemini
            elif model_provider == "custom" and model == "o4-mini":
                return model_params_dp_o4
            elif model_provider == "custom" and model == "gpt-5":
                return model_params_dp_gpt5
            elif model_provider == "deploy":
                return model_params_deploy_deepseek_r1
            elif model_provider == "azure" and model.startswith("gpt-5"):
                return model_params_azure_gpt5
            elif model.startswith("claude-"):
                return model_params_claude
            elif model.startswith("qwen"):
                return model_params_qwen
            else:
                return model_params

        # --- 1. Initialize Planner Model ---
        self.planner_model_config = set_model_config(planner_model_provider, planner_model).copy()
        planner_base_model = MODEL_MAPPING.get((planner_model_provider, planner_model), DEFAULT_MODEL)
        self.planner_model = LiteLlm(model=planner_base_model, **self.planner_model_config)
        self.planner_model_config["model_name"] = planner_model
        self.planner_model_config["model_provider"] = planner_model_provider

        # --- 2. Initialize Generator Model ---
        self.generator_model_config = set_model_config(generator_model_provider, generator_model).copy()
        generator_base_model = MODEL_MAPPING.get((generator_model_provider, generator_model), DEFAULT_MODEL)
        self.generator_model = LiteLlm(model=generator_base_model, **self.generator_model_config)
        self.generator_model_config["model_name"] = generator_model
        self.generator_model_config["model_provider"] = generator_model_provider

        # --- 3. Initialize Solver Model ---
        self.solver_model_config = set_model_config(solver_model_provider, solver_model).copy()
        # Initialize the model object using the selected config
        solver_base_model = MODEL_MAPPING.get((solver_model_provider, solver_model), DEFAULT_MODEL)
        self.solver_model = LiteLlm(model=solver_base_model, **self.solver_model_config)
        self.solver_model_config["model_name"] = solver_model
        self.solver_model_config["model_provider"] = solver_model_provider

        self.assessor_model_config = set_model_config(assessor_model_provider, assessor_model).copy()
        assessor_base_model = MODEL_MAPPING.get((assessor_model_provider, assessor_model), DEFAULT_MODEL)
        self.assessor_model = LiteLlm(model=assessor_base_model, **self.assessor_model_config)
        self.assessor_model_config["model_name"] = assessor_model
        self.assessor_model_config["model_provider"] = assessor_model_provider

def test_planner_model(config):
    # gemini-2.5-pro-preview-06-05
    # Test the solver model
    print(config.planner_model_config)
    print(config.planner_model._additional_args)
    print(config.planner_model.model)
    print(config.planner_model_config["model_name"])
    response = config.planner_model.llm_client.completion(
        messages=[
            {"role": "system", "content": "你是一个精通数据分析的助手。"},
            {"role": "user", "content": "帮我分析一下用户留存率下降的原因。"}
        ],
        model="custom/o4-mini",
        tools=[],
        **config.planner_model._additional_args
    )
    print(response)
    return

def test_generator_model(config):
    # gemini-2.5-pro-preview-06-05
    # Test the solver model
    print(config.generator_model_config)
    print(config.generator_model._additional_args)
    print(config.generator_model.model)
    print(config.generator_model_config["model_name"])
    response = config.generator_model.llm_client.completion(
        messages=[
            {"role": "system", "content": "你是一个精通数据分析的助手。"},
            {"role": "user", "content": "帮我分析一下用户留存率下降的原因。"}
        ],
        model="custom/o4-mini",
        tools=[],
        **config.generator_model._additional_args
    )
    print(response)
    return


def test_solver_model(config):
    # open ai o4-mini
    # Test the solver model
    print(config.solver_model_config)
    print(config.solver_model._additional_args)
    print(config.solver_model.model)
    print(config.solver_model_config["model_name"])
    response = config.solver_model.llm_client.completion(
        messages=[
            {"role": "system", "content": "你是一个精通数据分析的助手。"},
            {"role": "user", "content": "帮我分析一下用户留存率下降的原因。"}
        ],
        model="custom/o4-mini",
        tools=[],
        **config.solver_model._additional_args
    )
    print(response)
    return

def create_default_config(config_path) -> LLMConfig:
    return LLMConfig(config_path=config_path)

if __name__ == "__main__":
    # Example usage
    config = create_default_config()
    # test_planner_model(config)
    # test_generator_model(config)
    # test_solver_model(config)
