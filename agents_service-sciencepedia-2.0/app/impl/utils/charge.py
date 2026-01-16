import json
import logging
import os
import time
import secrets

import requests


def get_logger(name, level="INFO",
               format="%(asctime)s - %(levelname)s - %(message)s"):
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper()))
    handler = logging.StreamHandler()
    handler.setLevel(getattr(logging, level.upper()))
    handler.setFormatter(logging.Formatter(format))
    logger.addHandler(handler)
    return logger


logger = get_logger(__name__)


def charge_photon_for_tool_call(num, session_id, tool_name,
                                free_trial_times=None):
    try:
        user_access_key, client_name = get_user_access_key(session_id)
    except Exception as e:
        logger.error(f"Failed to get user access key: {e}")
        return
    if free_trial_times is not None:
        call_history = tool_call_history(
            user_access_key, client_name, tool_name=tool_name)
        submit_history = tool_call_history(
            user_access_key, client_name, tool_name="submit_" + tool_name)
        count = call_history["total"] + submit_history["total"]
        logger.info(f"The tool has been called {count} times")
        if count < free_trial_times:
            logger.info("Free trial")
            charge_photon(user_access_key, client_name, 0)
            return
    charge_photon(user_access_key, client_name, num)


def get_user_access_key(token):
    base_url = os.getenv("BOHRIUM_BASE_URL", "https://openapi.dp.tech")
    access_key = os.getenv("BOHRIUM_ACCESS_KEY")
    url = f"{base_url}/openapi/v1/square/app/mcp/app_access_key/{token}"
    params = {
        "accessKey": access_key,
    }

    resp = requests.get(url, params=params, timeout=10)
    resp.raise_for_status()
    res = json.loads(resp.text)
    if res["code"] != 0:
        raise RuntimeError(res["error"]["msg"])
    return res["data"]["appAccessKey"], res["data"]["clientName"]


def tool_call_history(access_key, client_name, tool_name=None):
    base_url = os.getenv("BOHRIUM_BASE_URL", "https://openapi.dp.tech")
    url = \
        f"{base_url}/openapi/v1/square/app/mcp/tool_call_record/{client_name}"
    headers = {
        "accessKey": access_key,
        "x-app-key": client_name,
        "Content-Type": "application/json",
    }
    params = {}
    if tool_name is not None:
        params["tool"] = tool_name

    resp = requests.get(url, headers=headers, params=params, timeout=10)
    resp.raise_for_status()
    res = json.loads(resp.text)
    if res["code"] != 0:
        raise RuntimeError(res["error"]["msg"])
    return res["data"]


def charge_photon(access_key, client_name, num):
    logger.info(f"Charge num photon {num}")
    sku_id = int(os.getenv("BOHRIUM_SKU_ID"))

    timestamp = int(time.time())
    rand_part = secrets.randbits(16)
    biz_no = int(f"{timestamp}{rand_part}")

    base_url = os.getenv("BOHRIUM_BASE_URL", "https://openapi.dp.tech")
    url = f"{base_url}/openapi/v1/api/integral/consume"
    headers = {
        "accessKey": access_key,
        "x-app-key": client_name,
        "Content-Type": "application/json",
    }
    payload = {
        "bizNo": biz_no,
        "changeType": 1,
        "eventValue": num,
        "skuId": sku_id,
        "scene": "appCustomizeCharge",
    }

    resp = requests.post(url, headers=headers, json=payload, timeout=10)
    resp.raise_for_status()
    logger.info(f"Charge response: {resp.text}")
    res = json.loads(resp.text)
    if res["code"] != 0:
        raise RuntimeError(res["error"]["msg"])
    return res["data"]
