import argparse
import os
import sys
from app.models import ArticleContent
from dp.agent.server import CalculationMCPServer
from typing import Optional

from app.impl.article_writer.pipeline import generate_article_pipeline
from app.impl.problem_generator import (
    generate_problems,
    solve_problems,
    verify_problems,
)
from app.impl.easy_knowledge_extractor.mcp import easy_knowledge_extractor
from app.impl import __path__
sys.path.extend(__path__)
from mcp_code_verifier import __path__ as mcp_code_verifier_path
from mcp_code_verifier.core.server import (
    execute_code,
    execute_codes_parallel,
    compute_score_parallel,
    list_supported_languages,
)


async def generate_article(
    topic: str,
    language: str,
    style_guide: Optional[str] = None,
    style_template: Optional[str] = None,
    mode: Optional[str] = None,
) -> ArticleContent:
    """
    Generate an article based on the query and system prompt.
    Args:
        topic (str): The user provided topic to write an article about
        language (str): The language of the article
        style_guide (Optional[str]): The style of the article
        style_template (Optional[str]): The style template of the article
        mode (Optional[str]): General vs. Pro
    Returns:
        article: ArticleContent
            topic (str): The user provided topic to write an article about
            style_guide (str): The style of the article
            language (str): The language of the article
            mode: General vs. Pro
            main_content (str): The main content of the article
    """
    article = await generate_article_pipeline(
        topic=topic,
        style_guide=style_guide,
        style_template=style_template,
        target_language=language,
        mode=mode,
    )
    return article


def sandbox_preprocess_func(executor, storage, kwargs):
    return {
        "type": "dispatcher",
        "machine": {
            "batch_type": "OpenAPI",
            "context_type": "OpenAPI",
            "remote_profile": {
                "access_key": os.getenv("BOHRIUM_ACCESS_KEY"),
                "project_id": int(os.getenv("BOHRIUM_PROJECT_ID")),
                "image_address": os.getenv("VERIFIER_SANDBOX_IMAGE"),
                "platform": "ali",
                "machine_type": os.getenv(
                    "VERIFIER_SANDBOX_MACHINE_TYPE", "c2_m4_cpu"),
            }
        },
        # always upload the package itself
        "python_packages": mcp_code_verifier_path,
    }, storage, kwargs


def storage_preprocess_func(executor, storage, kwargs):
    return executor, {
        "type": "https",
        "plugin": {
            "type": "bohrium",
            "access_key": os.getenv("BOHRIUM_ACCESS_KEY"),
            "project_id": int(os.getenv("BOHRIUM_PROJECT_ID")),
        }
    }, kwargs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="The agents_service MCP server")
    parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="Host to bind the server to (default: 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port for the server to listen on (default: 8000)",
    )
    args = parser.parse_args()

    mcp = CalculationMCPServer(
        "agents_service", host=args.host, port=args.port, fastmcp_mode=True,
        patch_close_connection=True)
    mcp.tool()(generate_article)
    mcp.tool()(generate_problems)
    mcp.tool()(solve_problems)
    mcp.tool()(verify_problems)
    mcp.tool(preprocess_func=sandbox_preprocess_func)(execute_code)
    mcp.tool(preprocess_func=sandbox_preprocess_func)(execute_codes_parallel)
    mcp.tool(preprocess_func=sandbox_preprocess_func)(compute_score_parallel)
    mcp.tool()(list_supported_languages)
    mcp.tool(preprocess_func=storage_preprocess_func)(
        easy_knowledge_extractor.fn)
    mcp.run(transport="sse")
