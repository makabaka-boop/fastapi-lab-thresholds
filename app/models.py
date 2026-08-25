from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from app.database import Base


class TestProject(Base):
    __tablename__ = "test_projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, unique=True, index=True)
    unit = Column(String(50), nullable=False, default="")
    normal_min = Column(Float, nullable=False)
    normal_max = Column(Float, nullable=False)
    warning_min = Column(Float, nullable=False)
    warning_max = Column(Float, nullable=False)
    is_enabled = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    samples = relationship("Sample", back_populates="project")


class Sample(Base):
    __tablename__ = "samples"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("test_projects.id"), nullable=False)
    sample_code = Column(String(100), nullable=False, index=True)
    value = Column(Float, nullable=False)
    auto_conclusion = Column(String(20), nullable=False)
    auto_reason = Column(Text, nullable=False)
    final_conclusion = Column(String(20), nullable=True)
    final_reason = Column(Text, nullable=True)
    reviewer = Column(String(100), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("TestProject", back_populates="samples")
    history = relationship("JudgmentHistory", back_populates="sample", order_by="JudgmentHistory.created_at.desc()")


class JudgmentHistory(Base):
    __tablename__ = "judgment_history"

    id = Column(Integer, primary_key=True, index=True)
    sample_id = Column(Integer, ForeignKey("samples.id"), nullable=False)
    conclusion_type = Column(String(20), nullable=False)
    conclusion = Column(String(20), nullable=False)
    reason = Column(Text, nullable=False)
    operator = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    sample = relationship("Sample", back_populates="history")
