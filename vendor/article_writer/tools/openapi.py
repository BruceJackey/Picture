from opensearch_dsl import Q, Search
import aiohttp
from typing import List
import dotenv
import os
import asyncio

dotenv.load_dotenv(override=True) 

class OpenAPIClient:
    def __init__(self):
        self.base_url = os.getenv("OPENAPI_BASE_URL", "https://qmaster-api.test.bohrium.com")
        self.index = os.getenv("OPENSEARCH_INDEX", "problems")
        self.headers = {
            "access-key": os.getenv("OPENAPI_ACCESS_KEY", "access_token")
        }

    def match_phrase_query(self, query, field, slop=None):
        n_words = len(query.split(" "))
        slop = max(n_words - 2, 3) if slop is None else slop
        params = {
            "_name": f"match_phrase_{field}",
            "query": query,
            "slop": slop,
        }
        return Q("match_phrase", **{field: params})
    
    def fuzzy_match_query(self, query, field, fuzziness=None, boost=0.2):
        fuzziness = "AUTO" if fuzziness is None else fuzziness
        params = {
            "_name": f"fuzzy_match_{field}",
            "query": query,
            "operator": "and",
            "fuzziness": fuzziness,
            "boost": boost,
        }
        return Q("match", **{field: params})
    

    def init_search(self):
        url = self.base_url + "/search"
        headers = self.headers
        async def search_opensearch(query: str, variations: List[str], fields: List, exclude_fields: List[str] = [], page: int = 1, page_size: int = 10):
            s = Search()

            q = Q('bool')
            for field in fields:
                for variation in variations:
                    q = q | self.match_phrase_query(variation, field)
                q = q | self.fuzzy_match_query(query, field)
            if exclude_fields is not None and len(exclude_fields) > 0:
                q = q & ~Q('bool', should=[Q('match_phrase', **{field: query}) for field in exclude_fields])
            q.minimum_should_match = 1

            s = s.query(q)
            s = s.extra(size=page_size, from_=page_size * (page - 1))
            try:
                async with aiohttp.ClientSession() as session:
                    params = {"index": self.index, "body": s.to_dict()}
                    async with session.post(url, headers=headers, json=params) as response:
                        response = await response.json()
                        return response
            except Exception as e:
                print(f"Error searching: {e}")
                return None
        return search_opensearch


    def init_mget(self):
        url = self.base_url + "/mget"
        headers = self.headers
        async def mget_opensearch(body: dict):
            try:
                async with aiohttp.ClientSession() as session:
                    params = {"index": self.index, "body": body}
                    async with session.post(url, headers=headers, json=params) as response:
                        response = await response.json()
                        return response
            except Exception as e:
                print(f"Error mget: {e}")
                return None
        return mget_opensearch
    
    def init_search_by_topic(self):
        url = self.base_url + "/search"
        headers = self.headers
        async def search_opensearch_by_topic(query: str, page: int = 1, page_size: int = 500):
            s = Search()

            q = Q('bool')
            q = q | self.match_phrase_query(query, "topic_name")
            q = q | self.fuzzy_match_query(query, "topic_name")
            q.minimum_should_match = 1

            s = s.query(q)
            s = s.extra(size=page_size, from_=page_size * (page - 1))
            try:
                async with aiohttp.ClientSession() as session:
                    params = {"index": self.index, "body": s.to_dict()}
                    async with session.post(url, headers=headers, json=params) as response:
                        response = await response.json()
                        return response
            except Exception as e:
                print(f"Error searching by topic: {e}")
                return None
        return search_opensearch_by_topic
    
    def init_get_all_fields(self):
        url = self.base_url + "/search"
        headers = self.headers
        async def get_all_fields():
            dsl_query = {
                "size": 0,
                "aggs": {
                    "unique_values_agg": {
                        "terms": {
                            "field": "field_name.keyword",
                            "size": 500  
                        }
                    }
                }
            }
            try:
                async with aiohttp.ClientSession() as session:
                    params = {"index": self.index, "body": dsl_query}
                    async with session.post(url, headers=headers, json=params) as response:
                        response_data = await response.json()
                        if response.status == 200 and 'aggregations' in response_data:
                            return response_data['aggregations']['unique_values_agg']['buckets']
                        else:
                            print(response)
                            print("No aggregations found in response or request failed")
                            return []
            except Exception as e:
                print(f"Error getting all fields: {e}")
                return None
        return get_all_fields

    def init_get_all_topics(self):
        url = self.base_url + "/search"
        headers = self.headers
        async def get_all_topics(field_name: str):
            dsl_query = {
                "size": 0,
                "query": {
                    "bool": {
                        "filter": [
                            {
                                "term": {
                                    "field_name.keyword": field_name
                                }
                            }
                        ]
                    }
                },
                "aggs": {
                    "unique_values_agg": {
                        "terms": {
                            "field": "topic_name.keyword",
                            "size": 500  
                        }
                    }
                }
            }
            try:
                async with aiohttp.ClientSession() as session:
                    params = {"index": self.index, "body": dsl_query}
                    async with session.post(url, headers=headers, json=params) as response:
                        response_data = await response.json()
                        if response.status == 200 and 'aggregations' in response_data:
                            return response_data['aggregations']['unique_values_agg']['buckets']
                        else:
                            print("No aggregations found in topics response")
                            return []
            except Exception as e:
                print(f"Error getting all topics: {e}")
                return None
        return get_all_topics
    
    def init_convert_to_html(self):
        url = self.base_url + "/convert_file"
        headers = self.headers
        async def convert_to_html(file_path: str):
            try:
                async with aiohttp.ClientSession() as session:
                    with open(file_path, "rb") as f:
                        # Create FormData object for multipart form data
                        data = aiohttp.FormData()
                        
                        # Add the file
                        data.add_field('file', f, 
                                     filename=os.path.basename(file_path), 
                                     content_type='text/markdown')
                        
                        # Add all other form fields
                        data.add_field("css", "style.css")
                        data.add_field("theme", "prism")
                        data.add_field("line_numbers", "true")
                        data.add_field("collapse", "15")
                        data.add_field("inline_lang", "python")
                        data.add_field("fold_sections", "Solution,Answer")
                        data.add_field("boxed_math", "true")
                        data.add_field("choice_options", "true")
                        data.add_field("mermaid", "true")
                        
                        async with session.post(url, headers=headers, data=data) as response:
                            text = await response.text()
                            if response.status != 200:
                                print(f"Error response: {text}")
                                return None
                            return text
            except Exception as e:
                print(f"Error converting to html: {e}")
                return None
        return convert_to_html


if __name__ == "__main__":
    openapi_client = OpenAPIClient()

    # get_all_fields = openapi_client.init_get_all_fields()
    # response = asyncio.run(get_all_fields())
    # print(json.dumps(response, indent=4))

    # get_all_topics = openapi_client.init_get_all_topics()
    # response = asyncio.run(get_all_topics("Quantum Information Quantum Computation"))
    # print(json.dumps(response, indent=4))

    # search_opensearch = openapi_client.init_search()
    # response = asyncio.run(search_opensearch(
    #     "small argument behavior of Bessel function",
    #     [
    #         "small argument behavior of Bessel function",
    #         "Bessel function small argument behavior",
    #         "power-series expansion near zero of Bessel function",
    #     ],
    #     ["problem", "solutions", "problem_thumbnail"],
    #     [],
    #     1,
    #     1
    # ))
    # print(json.dumps(response, indent=4))

    # search_opensearch_by_topic = openapi_client.init_search_by_topic()
    # response = asyncio.run(search_opensearch_by_topic(
    #     "small argument behavior of Bessel function",
    #     1,
    #     1
    # ))
    # print(json.dumps(response, indent=4))

    # problem_ids = [hit['_id'] for hit in response['hits']['hits']]
    # print(problem_ids)
    # get_problems = openapi_client.init_mget()
    # body = {"ids": problem_ids}
    # response = asyncio.run(get_problems(body))
    # print(json.dumps(response, indent=4))

    input_file = "README.md"
    output_file = "sample.html"
    convert_to_html = openapi_client.init_convert_to_html()
    index_html = asyncio.run(convert_to_html(input_file))
    if index_html is None:
        print("Failed to convert index to html")
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(index_html)
    print("Successfully converted index to html")
