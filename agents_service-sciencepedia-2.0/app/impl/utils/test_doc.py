import asyncio
import json
import sys
from problem_curator_new.solver_agent.agent import _get_rtd_tool
with open(sys.argv[1], "r") as f:
    config = json.load(f)
tool = config["solver"]["search_tool"]
if tool["type"] == "rtd":
    search_web_docs = _get_rtd_tool(
        url=tool["rtd_url"],
        mcp_server=tool["rtd_mcp_server"],
    )
    res = asyncio.run(search_web_docs("input"))
    print(res)
    assert res
