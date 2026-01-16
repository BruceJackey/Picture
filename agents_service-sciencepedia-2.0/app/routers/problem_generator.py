from fastapi import APIRouter
from typing import Optional
import asyncio

from app import models
from app.impl.problem_generator import generate_problems, solve_problems

router = APIRouter(
    prefix="/problem_generator",
    tags=["Problem Generator"], # Groups endpoints in the docs
)

@router.get("/")
def root():
    return {"message": (
        "Welcome to the Problem Generator!"
    )}

@router.post("/generate", response_model=models.GenerateProblemResponse)
def generate(request: models.GenerateProblemRequest):
    """Generate problems."""
    problems = generate_problems(
        subject=request.subject,
        field=request.field,
        count=request.count,
        difficulty=request.difficulty,
        education_level=request.education_level,
        instruction_type=request.instruction_type,
        planner_extra_instruction=request.planner_extra_instruction,
        generator_extra_instruction=request.generator_extra_instruction,
    )
    return problems

@router.post("/solve", response_model=models.SolveProblemResponse)
def solve(request: models.SolveProblemRequest):
    """Solve problems."""
    problems = solve_problems(
        subject=request.subject,
        field=request.field,
        problems=[problem.model_dump() for problem in request.problems],
    )
    return problems
