import asyncio
from problem_curator_new.solver_agent.agent import _submit_python_code

res = asyncio.run(_submit_python_code("print(1)", "", mode="mcp"))
print(res)
assert res["status"] == "ok"
