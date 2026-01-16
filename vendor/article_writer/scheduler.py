from __future__ import annotations

import os
import threading
import asyncio
from typing import List, Dict, Callable
from datetime import datetime
import logging

from article_writer.utils.logging_config import get_logger
from article_writer.agents.retriever_agent import RetrieverAgent
from article_writer.agents.writer_agent import WriterAgent
from article_writer.agents.insert_link import InsertLink

logger = get_logger(__name__)

litellm_logger = get_logger("LiteLLM")
litellm_logger.setLevel(logging.WARNING)

opensearch_logger = get_logger("opensearch")
opensearch_logger.setLevel(logging.WARNING)


async def bulk_process(agent: [RetrieverAgent | WriterAgent | InsertLink], config: Dict, inputs: List[Dict], job_func: Callable, root_folder: str = None, retry: int = 0,
    fallback_func: Callable = None):
    for input in inputs:
        if root_folder is not None:
            input["file_path"] = f"{root_folder}/{input.get('field_name', '').replace(' ', '_')}"
        else:
            input["file_path"] = input["target_folder"]
        if not os.path.exists(input["file_path"]):
            os.makedirs(input["file_path"], exist_ok=True)
        result = await job_func(agent, config, input)
        while result is not None and retry > 0:
            logger.error(f"[{threading.current_thread().name}] Error {result} for {input.get('batch_id', '')}")
            result = await job_func(agent, config, input)
            retry -= 1
        
        if result is not None and fallback_func is not None:
            result = await fallback_func(agent, config, input)
            if result is not None:
                logger.error(f"[{threading.current_thread().name}] Error {result} for fallback {input.get('batch_id', '')}")
                return

        if input.get('field_name') is not None:
            logger.info(
                f"[{threading.current_thread().name}]"
                + f"{job_func.__name__} for {input.get('field_name', '')} / {input.get('topic_name', '')} Done!"
            )
        elif input.get('keyword') is not None:
            logger.info(
                f"[{threading.current_thread().name}]"
                + f"{job_func.__name__} for {input.get('keyword', '')} Done!"
            )
        elif input.get('file_name') is not None:
            logger.info(
                f"[{threading.current_thread().name}]"
                + f"{job_func.__name__} for {input.get('file_name', '')} Done!"
            )
        elif input.get('target_folder') is not None:
            logger.info(
                f"[{threading.current_thread().name}]"
                + f"{job_func.__name__} for {input.get('target_folder', '')} Done!"
            )
        elif input.get('batch_id') is not None:
            logger.info(
                f"[{threading.current_thread().name}]"
                + f"{job_func.__name__} for {input.get('batch_id', '')} Done!"
            )
    return


def run_jobs(agent: [RetrieverAgent | WriterAgent | InsertLink], config: Dict, all_inputs: List[Dict], job_func: Callable, n_workers: int, root_folder: str, retry: int = 0):
    threads = []
    start_time = datetime.now()
    n_workers = min(n_workers, len(all_inputs))
    for i in range(n_workers):
        inputs = all_inputs[i::n_workers]
        logger.info(f"Worker {i} will process {len(inputs)} inputs")
        thread = threading.Thread(
            target=asyncio.run,
            args=[bulk_process(agent, config, inputs, job_func, root_folder, retry)],
            name=f"Worker-{i}"
        )
        threads.append(thread)
        thread.start()

    for thread in threads:
        thread.join()
    end_time = datetime.now()
    logger.info(f"\nAll workers have finished in {(end_time - start_time).total_seconds():.2f} seconds.")
