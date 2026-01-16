from pydantic import BaseModel, Field
from typing import List, Dict, Optional
import json


class ProblemInfo(BaseModel):
    problem_id: str = Field(..., description="The id of the core problem")
    field_name: str = Field(..., description="The broader academic field")
    topic_name: str = Field(..., description="The specific topic for the article")
    difficulty: str = Field(..., description="The difficulty of the problem")
    education_level: str = Field(..., description="The intended audience level")
    thumbnail: str = Field(..., description="A short description of the problem")

    @classmethod
    def from_dict(cls, data: Dict):
        mapping = {
            "doc_id": "problem_id",
            "level": "education_level",
            "problem_thumbnail": "thumbnail"
        }
        data = {mapping.get(k, k): v for k, v in data.items()}
        # Convert problem_id to string if it's not already
        if "problem_id" in data and not isinstance(data["problem_id"], str):
            data["problem_id"] = str(data["problem_id"])
        return cls(**data)


class ProblemDetails(BaseModel):
    problem_id: str = Field(..., description="The id of the core problem")
    field_name: str = Field(..., description="The broader academic field")
    topic_name: str = Field(..., description="The specific topic for the article")
    difficulty: str = Field(..., description="The difficulty of the problem")
    education_level: str = Field(..., description="The intended audience level")
    thumbnail: str = Field(..., description="A short description of the problem")
    problem: str = Field(..., description="The problem")
    solutions: Dict[str, str] = Field(..., description="The solution and answer of the problem")
    report: Optional[str] = Field(..., description="The analysis report of the problem")

    @classmethod
    def from_dict(cls, data: Dict):
        mapping = {
            "doc_id": "problem_id",
            "level": "education_level",
            "problem_thumbnail": "thumbnail",
        }
        data = {mapping.get(k, k): v for k, v in data.items()}
        # Convert problem_id to string if it's not already
        if "problem_id" in data and not isinstance(data["problem_id"], str):
            data["problem_id"] = str(data["problem_id"])
        if "solutions" in data and isinstance(data["solutions"], str):
            data["solutions"] = json.loads(data["solutions"])[-1]
        if "report" not in data:
            data["report"] = ""
        return cls(**data)


class ArticleContent(BaseModel):
    article_id: str = Field(..., description="The id of the article")
    entry_id: str = Field(..., description="The id of the entry")
    revision_number: str = Field(..., description="The revision number of the article")
    language: str = Field(..., description="The language of the article")
    audience: str = Field(..., description="The audience of the article")
    type: str = Field(..., description="AI / Human Generated")
    editor_ids: List[str] = Field(..., description="A list of editor ids of the article")
    article_type: str = Field(..., description="The type of the article, there are 4 types: theories_models, methods, interdisciplinary_connections, research_conclusions")
    article_name: str = Field(..., description="The name of the article")
    seo_title: str = Field(..., description="The SEO title of the article")
    seo_description: str = Field(..., description="The SEO description of the article")
    seo_keywords: List[str] = Field(..., description="The SEO keywords of the article")
    subject: str = Field(..., description="The subject of the article")
    difficulty: str = Field(..., description="The difficulty of the article")
    application_tags: List[str] = Field(..., description="A list of application tags of the article")
    controversy_tags: List[str] = Field(..., description="A list of controversy tags of the article")
    scope: str = Field(..., description="The scope of the article, the condition, boundary and limit of the theory, the application areas of the method, etc.")
    key_points: str = Field(..., description="The key points of the article")
    key_citation: str = Field(..., description="The single key citation of the article")
    main_content: str = Field(..., description="The main content of the article, including background, core concepts")
    applications: str = Field(..., description="The applications and interdisciplinary connections of the article")
    hands_on_practices: str = Field(..., description="The hands-on practices of the article")
    appendices: Dict[str, str] = Field(..., description="A dictionary of appendices of the article")
    citations: List[str] = Field(..., description="A list of citations of the article")
    style_guidelines: List[str] = Field(..., description="A list of style guidelines of the article")
    extra_information: str = Field(..., description="Extra information of the article")

    @classmethod
    def from_dict(cls, data: Dict):
        main_content = ""
        if data.get("introduction") is not None and data.get("principles_and_mechanisms") is not None:
            main_content += f"{data['introduction']}\n\n"
            main_content += f"{data['principles_and_mechanisms']}\n\n"
        elif data.get("main_content") is not None:
            main_content += f"{data['main_content']}\n\n"
        else:
            print("main_content is missing in the input data.")

        transformed_data = {
            "article_id": data.get("article_id", ""), #TODO
            "entry_id": data.get("entry_id", ""), #TODO
            "revision_number": data.get("revision_number", ""), #TODO
            "editor_ids": [w.strip() for w in data.get("editor_ids").split(",")] if data.get("editor_ids") else [], #TODO
            "language": data.get("language", ""),
            "audience": data.get("audience", ""),
            "type": data.get("type", ""),
            "article_type": data.get("article_type", ""),
            "article_name": data.get("article_name", ""),
            "subject": data.get("subject", ""),
            "difficulty": data.get("difficulty", ""),
            "seo_title": data.get("seo_title", ""),
            "seo_description": data.get("seo_description", ""),
            "seo_keywords": [w.strip() for w in data.get("seo_keywords").split(",")] if data.get("seo_keywords") else [],
            "application_tags": [w.strip() for w in data.get("application_tags").split(",")] if data.get("application_tags") else [],
            "controversy_tags": [w.strip() for w in data.get("controversy_tags").split(",")] if data.get("controversy_tags") else [],
            "scope": data.get("scope", ""),
            "key_points": data.get("key_points", ""),
            "key_citation": data.get("key_citation", ""),
            "main_content": main_content,
            "applications": data.get("applications", ""),
            "hands_on_practices": data.get("hands_on_practices", ""),
            "appendices": {},
            "citations": [w.strip() for w in data.get("citations").split(",")] if data.get("citations") else [],
            "style_guidelines": data.get("style_guidelines", []),
            "extra_information": data.get("extra_information", ""),
        }
        return cls(**transformed_data)
