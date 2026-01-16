import asyncio
import json
from article_writer.tools import opensearch
from article_writer.agents import writer_agent

if __name__ == "__main__":
    openapi_client = opensearch.OpenSearchClient()
    topic_name = "Derivation of the Bernoulli Equation From Euler Equation"

    search_opensearch = openapi_client.init_search()
    response = asyncio.run(search_opensearch(
        topic_name,
        [topic_name],
        ["problem", "solutions", "problem_thumbnail"],
        [],
        1,
        50
    ))
    print(json.dumps(response, indent=4))

    get_all_fields = openapi_client.init_get_all_fields()
    response = asyncio.run(get_all_fields())
    print(json.dumps(response, indent=4))
