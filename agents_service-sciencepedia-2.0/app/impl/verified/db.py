import enum
import os

from sqlalchemy import (
    Boolean,
    Column,
    Enum,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    TIMESTAMP,
    Text,
    create_engine,
    func,
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class VerifyStatus(enum.Enum):
    unverified = 0
    succeeded = 1
    solver_failed = 2
    problem_invalid = 3
    exec_error = 4
    inconsistent = 5


class ExecStatus(enum.Enum):
    none = 0
    succeeded = 1
    failed = 2


class Problem(Base):
    __tablename__ = "problems"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tool_unique_key = Column(String(256), index=True)
    tool_name = Column(String(256), index=True)
    image = Column(String(256))
    tool_field = Column(String(256), index=True)
    tool_topic = Column(String(256), index=True)
    task_id = Column(String(256), index=True)
    difficulty = Column(String(256))
    thumbnail = Column(Text)
    problem = Column(Text)
    score = Column(Integer, default=0)
    verify_status = Column(Enum(VerifyStatus), default=VerifyStatus.unverified)
    created_at = Column(TIMESTAMP(True), server_default=func.now())
    updated_at = Column(
        TIMESTAMP(True), server_default=func.now(), onupdate=func.now()
    )
    is_deleted = Column(Boolean, default=False)


class Solution(Base):
    __tablename__ = "solutions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    problem_id = Column(Integer)
    solution = Column(Text, nullable=True)
    answer = Column(Text, nullable=True)
    code = Column(Text, nullable=True)
    model = Column(String(256), nullable=True)
    session_id = Column(String(256), nullable=True)
    exec_status = Column(Enum(ExecStatus), default=ExecStatus.none)
    result = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    exec_time = Column(Float, nullable=True)
    created_at = Column(TIMESTAMP(True), server_default=func.now())
    updated_at = Column(
        TIMESTAMP(True), server_default=func.now(), onupdate=func.now()
    )
    is_deleted = Column(Boolean, default=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["problem_id"],
            ["problems.id"],
        ),
    )


if __name__ == "__main__":
    db = create_engine(os.getenv("QA_DB_URL"))
    Base.metadata.reflect(bind=db)
    Base.metadata.create_all(db)
