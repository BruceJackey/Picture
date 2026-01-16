import requests
import logging
import os
import dotenv
from typing import List, Dict
import json
dotenv.load_dotenv(override=True)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class literature_api:
    def __init__(self):
        self.base_url = os.getenv("LITERATURE_API_BASE_URL")
        self.auth_token = os.getenv("LITERATURE_API_AUTH_TOKEN")
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'Authorization': self.auth_token
        })

    def test_vectorize(self, text: str, provider: str):
        """
        {
            "text": "测试测试向量向量返回什么返回什么",
            "provider": "dashscope"
        }
        """
        payload = {
            "text": text,
            "provider": provider
        }
        try:
            response = self.session.post(f"{self.base_url}/api/v1/test/vectorize", json=payload)
            response.raise_for_status()
            response_json = response.json()
            business_code = response_json.get("code")
            if business_code != 0:
                logger.error(f"vectorize error: {response_json}")
                return None
            return response_json
        except requests.exceptions.RequestException as e:
            logger.error(f"vectorize error: {e}")
            return {"code": -1, "message": str(e)}
    
    def taxon_vectorize(self, tag_ids: List[int], node_ids: List[str]):
        """
        {
            "tag_ids": [1, 2, 3],
            "node_ids": ["domain-physics", "subdomain-computational-fluid-dynamics", "tool-openfoam"]
        }
        """
        payload = {
            "tag_ids": tag_ids,
            "node_ids": node_ids
        }
        try:
            response = self.session.post(f"{self.base_url}/api/v1/tool/taxonomy/vectorize", json=payload)
            response.raise_for_status()
            response_json = response.json()
            business_code = response_json.get("code")
            if business_code != 0:
                logger.error(f"vectorize error: {response_json}")
                return None
            return response_json
        except requests.exceptions.RequestException as e:
            logger.error(f"vectorize error: {e}")
            return {"code": -1, "message": str(e)}
    

    def taxon_hybrid_search(self, text: str, keywords: Dict[str, float], k: int):
        """
        {
            "text": "machine learning neural networks",
            "keywords": {
                "machine learning": 2.0,
                "neural networks": 1.5,
                "deep learning": 1.0
            },
            "k": 200
        }
        """
        payload = {
            "text": text,
            "keywords": keywords,
            "k": k
        }
        try:
            response = self.session.post(f"{self.base_url}/api/v1/tool/taxonomy/search/hybrid", json=payload)
            response.raise_for_status()
            response_json = response.json()
            business_code = response_json.get("code")
            if business_code != 0:
                logger.error(f"hybrid search error: {response_json}")
                return None
            return response_json
        except requests.exceptions.RequestException as e:
            logger.error(f"hybrid search error: {e}")
            return {"code": -1, "message": str(e)}
    
    def taxon_similarity(self, text: str, keywords: Dict[str, float], target: Dict):
        """
        {
            "text": "string",
            "keywords": {
                "molecular dynamics": 0
            },
            "target": {
                "node_ids": [
                    "field-physics"
                ],
                "tag_ids": [
                    0
                ]
            }
        }
        """
        payload = {
            "text": text,
            "keywords": keywords,
            "target": target
        }
        try:
            response = self.session.post(f"{self.base_url}/api/v1/tool/taxonomy/compare", json=payload)
            response.raise_for_status()
            response_json = response.json()
            business_code = response_json.get("code")
            if business_code != 0:
                logger.error(f"similarity error: {response_json}")
                return None
            return response_json
        except requests.exceptions.RequestException as e:
            logger.error(f"similarity error: {e}")
            return {"code": -1, "message": str(e)}
    

    def tool_doc_refresh(self, tool_id: int):
        """
        {
            "tool_id": 1
        }
        """
        payload = {
            "tool_id": tool_id
        }
        try:
            response = self.session.post(f"{self.base_url}/api/v1/tool/doc/refresh", json=payload)
            response.raise_for_status()
            response_json = response.json()
            business_code = response_json.get("code")
            if business_code != 0:
                logger.error(f"refresh error: {response_json}")
                return None
            return response_json
        except requests.exceptions.RequestException as e:
            logger.error(f"refresh error: {e}")
            return {"code": -1, "message": str(e)}

def pretty_print(data):
    print(json.dumps(data, indent=4, ensure_ascii=False))

if __name__ == "__main__":
    api = literature_api()
    node_ids = [
        "domain-physics_&_engineering_physics",
        "subdomain-physics_&_engineering_physics-control,_inverse_problems_&_optimization_ecosystem"
    ]
    tag_ids = [
        1,2,3,4,5,6,7,8,9
    ]
    profile = """
    pyMACE offers an advanced AI for Science capability, providing a Python-based, multi-objective adaptive constrained Bayesian optimization algorithm that empowers AI Agents to autonomously and efficiently navigate complex parameter spaces for scientific discovery.
    """
    keywords = {
        "bayesian-optimization": 1.0,
        "gaussian-processes": 1.0,
        "optimization": 1.0
    }
    description = """
    pyMACE is a powerful Python implementation of the Multi-Objective Adaptive Constrained Estimation (MACE) Bayesian [optimization algorithm](@keyword=optimization_algorithm). It leverages GPy as its backend for Gaussian Processes, providing a robust and efficient framework for optimizing complex systems, especially when dealing with noisy objective functions, high-dimensional parameter spaces, and explicit constraints.\n\nThis tool is invaluable across a wide spectrum of scientific and engineering disciplines where efficient parameter tuning, experimental design, and [model optimization](@keyword=model_optimization) are critical. In the realm of Bioinformatics and Medical Data Analytics, pyMACE can be applied to optimize hyperparameter selection for intricate models, such as Polygenic Risk Scoring (PRS-CS), ensuring effective regularization and guarding against overfitting while navigating limited evaluation budgets. For example, it can efficiently find optimal parameters for deep neural survival models, considering factors like network depth, width, learning rate, and [weight decay](@keyword=weight_decay), even under noisy training conditions and computational resource constraints.\n\nBeyond biological applications, pyMACE offers significant advantages in general Computational Biology, Statistical Inference, and AI in Medicine. It provides a more sample-efficient alternative to traditional grid or [random search](@keyword=random_search) methods for [hyperparameter tuning](@keyword=hyperparameter_tuning), which is particularly beneficial when evaluations are costly or time-consuming. In clinical settings, such as optimizing Deep Brain Stimulation (DBS) programming in Psychiatry, pyMACE can derive parameter search strategies to converge on clinical benefit with minimal adverse effects, effectively balancing multiple objectives under complex physiological constraints. By automating and intelligentizing the search for optimal configurations, pyMACE accelerates the development and validation of scientific models and experimental protocols, allowing researchers to explore vast parameter spaces more effectively.
    """
    keypoints = """
    pyMACE serves as a critical AI for Science infrastructure component, offering an advanced, machine-readable Python library for multi-objective, adaptive, and constrained Bayesian optimization. Its out-of-the-box capabilities enable AI Agents to autonomously perform sophisticated hyperparameter tuning, optimize experimental designs, and efficiently solve complex inverse problems under various scientific and engineering constraints.
    """
    target = {
        "node_ids": node_ids,
        "tag_ids": tag_ids
    }
    tool_id = 573
    print(len(profile), len(keypoints), len(description))


    ## test 1: vectorize
    # response = api.taxon_vectorize(tag_ids, node_ids)
    # print(response)

    ## test 2: hybrid search
    response = api.taxon_hybrid_search(keypoints, keywords, 200)
    pretty_print(response)
    with open("keypoints_response.json", "w", encoding="utf-8") as f:
        json.dump(response, f, indent=4, ensure_ascii=False)
    
    # response = api.taxon_hybrid_search(description, keywords, 200)
    # pretty_print(response)
    # with open("description_response.json", "w", encoding="utf-8") as f:
    #     json.dump(response, f, indent=4, ensure_ascii=False)

    ## test 3: similarity
    # response = api.taxon_similarity(profile, keywords, target)
    # pretty_print(response)
    # with open("similarity.json", "w", encoding="utf-8") as f:
    #     json.dump(response, f, indent=4, ensure_ascii=False)

    ## test 4: refresh
    # response = api.tool_doc_refresh(tool_id)
    # pretty_print(response)