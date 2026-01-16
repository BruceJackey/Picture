import logging
import math
import os
import requests
import time

from dotenv import load_dotenv
load_dotenv()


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
BASE = os.getenv("BOHRIUM_OPENAPI_BASE_URL", "https://openapi.dp.tech/openapi/v1")
ACCESS_KEY = os.getenv("BOHRIUM_ACCESS_KEY")
HEADERS = {
    "accept": "application/json, text/plain, */*",
    "content-type": "application/json",
}
SKU_ID_MAP = {
    "c2_m4_cpu": 4689,
    "c4_m8_cpu": 4690,
    "c16_m32_cpu": 4691,
    "c32_m64_cpu": 395,
    "c4_m15_1 * NVIDIA T4": 404,
    "c12_m92_1 * NVIDIA V100": 4698,
}


def create_app(app_key: str):
    url = f"{BASE}/square/app/admin/add"
    data = {"appKey": app_key, "title": app_key, "appType": 6}
    r = requests.post(url, json=data, headers=HEADERS, params={"accessKey": ACCESS_KEY})
    return r.json()


def list_apps():
    url = f"{BASE}/square/app/admin/list?scene=all&type=6&page=1&pageSize=50"
    r = requests.get(url, headers=HEADERS, params={"accessKey": ACCESS_KEY})
    apps = r.json()["data"]["item"]
    return apps


def create_version(app_key: str, version: str, image_url: str, port=8000):
    url = f"{BASE}/square/app/admin/version/add"

    apps = list_apps()
    app_info = [a for a in apps if a["appKey"] == app_key][0]
    nas_path = app_info["spacePath"].replace("launching/", "")

    dataset_path = os.getenv("TOOL_MCP_DATASET_PATH")
    body = {
        "appKey": app_key,
        "name": version,
        "imageType": 1,
        "entryPoint": (
            'python3 -m pip install mcp -i https://mirrors.aliyun.com/pypi/simple || '
            '(python3 -m pip install -U pip -i https://mirrors.aliyun.com/pypi/simple; '
            'python3 -m pip install --break-system-packages mcp -i https://mirrors.aliyun.com/pypi/simple) && '
            f'cd {dataset_path}/agents_service-sciencepedia-2.0/app/impl && '
            f'python3 -m mcp_code_verifier.core.server --host 0.0.0.0 --port {port}'
        ),
        "port": port,
        "entrypointUrl": "sse",
        "imageUrl": image_url,
        "mcpVersionType": 0,
        "nasPath": nas_path,
    }

    r = requests.post(url, json=body, headers=HEADERS, params={"accessKey": ACCESS_KEY})
    return r.json()


def list_versions(app_key: str):
    page_size = 10
    versions = []
    url = f"{BASE}/square/app/admin/version/list?page=1&pageSize={page_size}&appKey={app_key}"
    r = requests.get(url, headers=HEADERS, params={"accessKey": ACCESS_KEY})
    versions.extend(r.json()["data"]["items"])
    total = r.json()["data"]["total"]
    for i in range(2, math.ceil(total / page_size) + 1):
        url = f"{BASE}/square/app/admin/version/list?page={i}&pageSize={page_size}&appKey={app_key}"
        r = requests.get(url, headers=HEADERS, params={"accessKey": ACCESS_KEY})
        versions.extend(r.json()["data"]["items"])
    return versions


def deploy_version(app_key: str, version_id: int, machine_type="c4_m8_cpu", replicas=1, datasets=None):
    url = f"{BASE}/square/app/admin/web/add"

    body = {
        "versionId": version_id,
        "skuId": SKU_ID_MAP[machine_type],
        "replicas": replicas,
        "projectId": int(os.getenv("BOHRIUM_PROJECT_ID")),
        "appKey": app_key,
        "datasets": datasets or [],
    }

    r = requests.post(url, json=body, headers=HEADERS, params={"accessKey": ACCESS_KEY})
    return r.json()


def list_services(app_key: str):
    page_size = 10
    services = []
    url = f"{BASE}/square/app/admin/web/list?page=1&pageSize={page_size}&appKey={app_key}"
    r = requests.get(url, headers=HEADERS, params={"accessKey": ACCESS_KEY})
    services.extend(r.json()["data"]["items"])
    total = r.json()["data"]["total"]
    for i in range(2, math.ceil(total / page_size) + 1):
        url = f"{BASE}/square/app/admin/web/list?page={i}&pageSize={page_size}&appKey={app_key}"
        r = requests.get(url, headers=HEADERS, params={"accessKey": ACCESS_KEY})
        services.extend(r.json()["data"]["items"])
    return services


def stop_service(app_key: str, service_id: int):
    url = f"{BASE}/square/app/admin/web/stop"
    body = {
        "appKey": app_key,
        "serviceId": service_id,
    }
    r = requests.post(url, json=body, headers=HEADERS, params={"accessKey": ACCESS_KEY})
    return r.json()


def restart_service(app_key: str, service_id: int):
    url = f"{BASE}/square/app/admin/web/rstart"
    body = {
        "appKey": app_key,
        "serviceId": service_id,
    }
    r = requests.post(url, json=body, headers=HEADERS, params={"accessKey": ACCESS_KEY})
    return r.json()


def get_test_url(service_id: int):
    url = f"{BASE}/square/app/mcp_service_config?serviceId={service_id}"
    r = requests.get(url, headers=HEADERS, params={"accessKey": ACCESS_KEY})
    return r.json()["data"]["mcpServers"]


def deploy_mcp_server(app_key, image_url, version_name, machine_type="c4_m8_cpu", replicas=1):
    versions = list_versions(app_key)
    if not versions or len([v for v in versions if v["version"] == version_name]) == 0:
        res = create_version(app_key, version_name, image_url)
        logger.info(f"Version {version_name} created: {res}")
    while True:
        versions = list_versions(app_key)
        version = [v for v in versions if v["version"] == version_name][0]
        version_id = version["id"]
        status = version["status"]
        if status == 20:
            logger.info(f"Version {version_name} status: creating image")
            time.sleep(1)
        elif status == 3:
            logger.info(f"Version {version_name} status: ready")
            break
        else:
            raise ValueError(f"Unexpected version status {status}")

    services = list_services(app_key)
    if not services or len([s for s in services if s["version"] == version_name]) == 0:
        res = deploy_version(app_key, version_id, machine_type=machine_type, replicas=replicas, datasets=[{
            "datasetId": int(os.getenv("TOOL_MCP_DATASET_ID")),
            "versionId": int(os.getenv("TOOL_MCP_DATASET_VERSION_ID")),
        }])
        logger.info(f"Service {version_name} created: {res}")
    while True:
        time.sleep(1)
        services = list_services(app_key)
        service = [s for s in services if s["version"] == version_name][0]
        service_id = service["service_id"]
        status = service["status"]
        if status == 0:
            logger.info(f"Service {version_name} status: creating")
            time.sleep(1)
        elif status == 1:
            logger.info(f"Service {version_name} status: waiting")
            time.sleep(1)
        elif status == 2:
            logger.info(f"Service {version_name} status: running")
            break
        elif status == 4:
            logger.info(f"Service {version_name} status: stopped")
            res = restart_service(app_key, service_id)
            logger.info(f"Service {version_name} restarted: {res}")
        else:
            raise ValueError(f"Unexpected service status {status}")

    mcp_url = get_test_url(service_id)[app_key]["url"]
    return mcp_url


def stop_mcp_server(app_key, version_name):
    services = list_services(app_key)
    if not services or len([s for s in services if s["version"] == version_name]) == 0:
        logger.warning(f"Service {version_name} not found")
    else:
        service = [s for s in services if s["version"] == version_name][0]
        service_id = service["service_id"]
        res = stop_service(app_key, service_id)
        logger.info(f"Service {version_name} stopped: {res}")
