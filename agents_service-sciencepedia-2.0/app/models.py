from pydantic import BaseModel, Field
from typing import Dict, List, Optional
import json

class KnowledgeParseContent(BaseModel):
    language: str = Field(..., description="The language of the article")
    input_txt_link: str = Field(..., description="The user provided input text to parse")
    model_name: str = Field(..., description="The model name used to generate the structured knowledge")
    structured_knowledge: str = Field(..., description="The structured knowledge of the input text")

    @classmethod
    def from_dict(cls, data: Dict):
        transformed_data = {
            "language": data.get("language", ""),
            "input_txt_link": data.get("input_txt_link", ""),
            "model_name": data.get("model_name", ""),
            "structured_knowledge": data.get("structured_knowledge", ""),
        }
        return cls(**transformed_data)

class KnowledgeParseRequest(BaseModel):
    input_txt_link: str = Field(..., description="The user provided input text to parse")
    language: str = Field(..., description="The language of the input text")
    model_name: Optional[str] = Field(None, description="The model name used to generate the structured knowledge")

class ArticleContent(BaseModel):
    topic: str = Field(..., description="The user provided topic to write an article about")
    style_guide: str = Field(..., description="The style of the article")
    language: str = Field(..., description="The language of the article")
    mode: str = Field(..., description="The mode: general vs. advanced")
    main_content: str = Field(..., description="The main content of the article")

    @classmethod
    def from_dict(cls, data: Dict):
        transformed_data = {
            "topic": data.get("topic", ""),
            "style_guide": data.get("style_guide", ""),
            "language": data.get("language", ""),
            "mode": data.get("mode", ""),
            "main_content": data.get("main_content", ""),
        }
        return cls(**transformed_data)

class ArticleRequest(BaseModel):
    topic: str = Field(..., description="The user provided topic to write an article about")
    language: str = Field(..., description="The language of the article")
    style_guide: Optional[str] = Field(None, description="The style of the article")
    style_template: Optional[str] = Field(None, description="The style template of the article")
    mode: Optional[str] = Field(None, description="general vs. advanced")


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


class GenerateProblemRequest(BaseModel):
    subject: str = Field(..., description="which subject to generate problems for")
    field: str = Field(..., description="which field to generate problems for")
    count: int = Field(..., description="how many problems to generate")
    difficulty: str = Field("advanced_undergraduate", description="")
    education_level: str = Field("advanced_undergraduate", description="")
    instruction_type: str = Field("general_python", description="")
    planner_extra_instruction: str = Field("Please cover a diverse topics related to it.", description="")
    generator_extra_instruction: str = Field("Please ensure the developed problem is unfamiliar to you.", description="")


class Problem(BaseModel):
    task_id: str = Field(..., description="id of the problem")
    problem: str = Field(..., description="content of the problem")
    answer_type: str = Field(..., description="multiple_choice, calculation, proof, etc")
    solution: str = Field(None, description="solution generated by the problem generator")
    answer: str = Field(None, description="answer generated by the problem generator")


GenerateProblemResponse = List[Problem]


class SolveProblemRequest(BaseModel):
    subject: str = Field(..., description="which subject the problems belong to")
    field: str = Field(..., description="which field the problems belong to")
    problems: List[Problem] = Field(..., description="a list of problems")


SolveProblemResponse = List[Problem]
