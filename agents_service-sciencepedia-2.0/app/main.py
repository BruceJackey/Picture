from fastapi import FastAPI
from .routers import article_writer
from .routers import knowledge_parser
from .routers import problem_generator

app = FastAPI(
    title="My Scalable FastAPI App",
    description="A more structured and scalable FastAPI project.",
    version="1.0.0",
)

app.include_router(article_writer.router)
app.include_router(knowledge_parser.router)
app.include_router(problem_generator.router)

@app.get("/")
def read_root():
    """A simple root endpoint that returns a welcome message."""
    return {"message": "Welcome to the Scalable FastAPI Scaffold!"}