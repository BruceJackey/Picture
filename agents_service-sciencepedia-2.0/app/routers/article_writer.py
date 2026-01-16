from fastapi import APIRouter
from typing import Optional
import asyncio

from app import models
from app.impl.article_writer.pipeline import generate_article_pipeline

router = APIRouter(
    prefix="/article_writer",
    tags=["Article Writer"], # Groups endpoints in the docs
)

@router.get("/")
def root():
    return {"message": (
        "Welcome to the Article Writer!"
        + " Please provide a topic, a target language, a style guide and a model name to generate an article."
    )}

@router.post("/", response_model=models.ArticleContent)
def generate_article(request: models.ArticleRequest):
    """Generate an article based on the query and system prompt."""
    article = asyncio.run(generate_article_pipeline(
        topic=request.topic,
        style_guide=request.style_guide,
        target_language=request.language,
        model_name=request.model_name
    ))
    return article
