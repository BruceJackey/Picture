import asyncio
import argparse
from dotenv import load_dotenv
load_dotenv()
from filelock import FileLock
from problem_curator.utils import load_config

from google.adk import Runner
from google.adk.artifacts import InMemoryArtifactService
from google.adk.cli.utils import logs
from google.adk.sessions import InMemorySessionService
from google.adk.sessions import Session
from google.genai import types
from problem_curator.llm_config import create_default_config
from problem_curator.agent import init_planner_agent
from problem_curator.agent import init_loop_generator_agent
from problem_curator.agent import init_loop_solver_agent
from problem_curator.agent import init_loop_problem_solver_agent
from problem_curator.agent import init_topic_agent
from problem_curator.agent import init_thumbnail_agent

# without lock, data race in parallel run will cause FileExistsError
lock_path = "problem_curator/.problem_curator.lock"
with FileLock(lock_path):
    logs.log_to_tmp_folder()

async def run_prompt(runner, session: Session, new_message: str):
    content = types.Content(
        role="user", parts=[types.Part.from_text(text=new_message)]
    )
    print("** User says:", content.model_dump(exclude_none=True))
    async for event in runner.run_async(
        user_id=session.user_id,
        session_id=session.id,
        new_message=content,
    ):
        if event.content and event.content.parts and event.content.parts[0].text:
            print(f"** {event.author}: {event.content.parts[0].text}")

def get_worker_agent(agent_type: str, llm_config, config):
    """Factory function to create the appropriate worker agent"""
    agent_map = {
        'planner': lambda: init_planner_agent(llm_config, config),
        'generator': lambda: init_loop_generator_agent(llm_config, config),
        'solver': lambda: init_loop_solver_agent(llm_config, config),
        'problem_solver': lambda: init_loop_problem_solver_agent(llm_config, config),
        "generator_solver":lambda: init_loop_generator_agent(llm_config, config),
        'topic': lambda: init_topic_agent(llm_config, config),
        'thumbnail': lambda: init_thumbnail_agent(llm_config, config)
    }

    if agent_type not in agent_map:
        raise ValueError(f"Unknown agent type: {agent_type}. Choose from: {list(agent_map.keys())}")

    return agent_map[agent_type]()

async def main():
    # Parse command line arguments

    parser = argparse.ArgumentParser(description="Problem Curator - Generate and solve problems")
    parser.add_argument(
        '-a', '--agent',
        choices=['planner', 'generator', 'solver', "problem_solver", "generator_solver", 'topic', 'thumbnail'],
        default='generator',
        help='Specify which worker agent to use (default: generator)'
    )
    parser.add_argument(
        '-f', '--file', 
        default="./problem_curator/configs/problems_config.json",
        help='Path to the problems configuration file.'
    )
    parser.add_argument(
        '-m', '--model', 
        default="./problem_curator/configs/model_config.json",
        help='Path to the model configuration file.'
    )
    parser.add_argument(
        '-c', '--concurrent',
        type=int,
        default=100,
        help='Max concurrent tasks per process (default: 50, 建议自部署模型使用10-20)'
    )
    parser.add_argument(
        '-t', '--tool_name',
        type=str,
        help='Tool name to be used in planner'
    )
    args = parser.parse_args()

    problems_config_file = args.file
    model_path = args.model

    k = load_config(model_path).get("k", 1)

    app_name = "problem_curator"
    user_id_1 = "user1"
    session_service = InMemorySessionService()
    artifact_service = InMemoryArtifactService()
    llm_config = create_default_config(config_path=model_path)
    problems_config = load_config(problems_config_file)
    for config in problems_config:
        config["tool_name"] = args.tool_name
    print(f"Using {args.agent} agent")

    session = await session_service.create_session(
                app_name=app_name, 
                user_id=user_id_1,
                state={
                    "agent_type": args.agent,
                    "k": k,  #对每个field每次至多生成k题
                    "work_state": "running",
                    "worker_type": args.agent,
                }
            )

    semaphore = asyncio.Semaphore(args.concurrent)

    async def worker_task(i, config):
        async with semaphore:
            try:
                print(f"------------------------------------")
                print(f"Starting config {i}: {config.get('field', 'unknown_field')} with {args.agent} agent")

                config["agent_type"] = args.agent
                config["model_path"] = model_path

                # Create the worker agent based on the argument
                worker_agent = get_worker_agent(args.agent, llm_config, config)

                runner = Runner(
                    app_name=app_name,
                    agent=worker_agent,
                    artifact_service=artifact_service,
                    session_service=session_service,
                )

                user_input = "start"
                await run_prompt(runner, session, user_input)
                return True
            except Exception as e:
                import traceback
                traceback.print_exc()
                with open("err.log", "a") as f:
                    f.write(f"Error processing {config.get('subject')}/{config.get('field')}: {e}\n")
                print(f"❌ Error processing config {i} with {args.agent} agent: {e}")
                return False

    tasks = [worker_task(i, config) for i, config in enumerate(problems_config)]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    print(f"{len([r for r in results if r is True])} of {len(problems_config)} configs succeeded")

if __name__ == "__main__":
    asyncio.run(main())
