from fastapi import APIRouter
import asyncio

from app import models
from app.impl.knowledge_parser.pipeline import parse_knowledge_pipeline

router = APIRouter(
    prefix="/knowledge_parser",
    tags=["Knowledge Parser"], # Groups endpoints in the docs
)

@router.get("/")
def root():
    return {"message": (
        "Welcome to the Knowledge Parser!"
        + " Please provide a input text, a target language and a model name to parse the knowledge."
    )}


@router.get("/upload_input")
def upload_input_txt():
    """Upload the input text."""
    return {"message": "Upload the input text."}


@router.post("/parse_and_upload", response_model=models.KnowledgeParseContent)
def parse_knowledge(request: models.KnowledgeParseRequest):
    """Parse the knowledge based on the input text."""
    article = asyncio.run(parse_knowledge_pipeline(
        input_txt_link=request.input_txt_link,
        target_language=request.language,
        model_name=request.model_name
    ))
    return article
