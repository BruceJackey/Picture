from re import L
import traceback
import logging
import asyncio
from typing import Optional
from mcp.server.fastmcp.server import Context

from app.impl.utils.charge import charge_photon_for_tool_call
from app.models import ArticleContent
from app.impl.article_writer.agent import ArticleWriterAgent
from app.impl.article_writer import prompt
from app.impl.utils.xml import xml_to_dict

logger = logging.getLogger(__name__)

async def generate_article_pipeline(
    topic: str,
    style_guide: Optional[str],
    style_template: Optional[str],
    target_language: Optional[str],
    mode: Optional[str],
    context: Context = None,
) -> ArticleContent:
    """Generate an article based on the query and system prompt."""
    try:
        article_writer_agent = ArticleWriterAgent()
        cost_info = []

        mode = mode or "general"
        style_guide = style_guide or prompt.STYLE_TEMPLATES.get(style_template, prompt.POPULAR_SCIENCE_STYLE_TEMPLATE)
        target_language = target_language or "en-US"

        # step 1: construct topic name query keywords
        _, _, keywords, cost = await article_writer_agent.construct_query_keywords(topic)
        cost_info.append(cost)

        # step 2: get topic problems and cross-field relevant problems
        cross_field_problems = []
        if keywords is not None:
            cross_field_problems = await article_writer_agent.relevant_problems(topic, keywords.keywords)

        # step 3: select problems for "what-why", "applications"
        inputs = prompt.SelectProblemsInput(
            topic=topic,
            problems=cross_field_problems,
        ).model_dump()
        _, _, selected_problems, cost = await article_writer_agent.select_problems(inputs, mode, prompt.SELECT_PROBLEMS_PROMPT)
        cost_info.append(cost)
        selected_problems_dict = xml_to_dict(selected_problems)
        selected_problems_dict = await article_writer_agent.get_problem_details(selected_problems_dict)

        # step 4: write article
        core_problems = selected_problems_dict.get('what_why', [])
        applications_problems = selected_problems_dict.get('application', [])
        article_inputs = await article_writer_agent.construct_article_inputs(topic, core_problems, applications_problems)

        _, _, article, cost = await article_writer_agent.write_article(article_inputs, style_guide, target_language, mode)
        cost_info.append(cost)

        total_cost = sum([cost.get('cost', 0) for cost in cost_info if cost is not None])
        cost_info = {
            "total_cost": total_cost,
            "cost_info": cost_info
        }
        # with open(f"{topic}_{model_name}_{target_language}_style_cost_info.json", "w", encoding="utf-8") as f:
        #     json.dump(cost_info, f)

        result = ArticleContent(
            topic=topic,
            style_guide=style_guide,
            language=target_language,
            mode=mode,
            main_content=article,
        )

        # with open(f"{topic}_{model_name}_{target_language}_style_article.json", "w", encoding="utf-8") as f:
        #     f.write(result.model_dump_json(indent=4))

        logger.info(f"Article generated successfully for topic: {topic}, mode: {mode}, language: {target_language}, style_guide: {style_guide}")
        
        if mode == "advanced":
            photon_cost = 300
        elif mode == "general":
            photon_cost = 100

        # if related_problems is not None and len(related_problems) > 0:
        #     photon_cost += 1500

        if result.main_content is not None and context is not None:
            session_id = context.request_context.request.query_params["session_id"]
            charge_photon_for_tool_call(
                num=photon_cost,
                session_id=session_id,
                tool_name="generate_article",
                free_trial_times=3,
            )

        return result
    except Exception as e:
        logger.error(f"Error generating article: {e}", traceback.format_exc())
        return

if __name__ == "__main__":
    style_guide = "2025年诺奖物理学奖颁给了quantum tunneling和超导量子比特。写一篇这一主题的深度科学新闻稿"
    response = asyncio.run(generate_article_pipeline(
        "超导量子比特", None, "sci-fi", "zh-CN", "general"
    ))
    print(response.model_dump_json(indent=4))