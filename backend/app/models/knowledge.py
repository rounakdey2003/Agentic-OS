from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import JSONType, OrgScopedMixin, SoftDeleteMixin, TimestampMixin, new_uuid


class KnowledgeDocument(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="SOP", index=True)
    department: Mapped[str] = mapped_column(String(80), default="All", index=True)
    source: Mapped[str] = mapped_column(String(120), default="Enterprise Policy Manual")
    file_name: Mapped[str] = mapped_column(String(200), default="")
    file_type: Mapped[str] = mapped_column(String(20), default="txt")
    version: Mapped[int] = mapped_column(Integer, default=1)
    processing_status: Mapped[str] = mapped_column(String(40), default="indexed")
    access_roles: Mapped[list] = mapped_column(
        JSONType, default=lambda: ["Admin", "Operations Manager", "Finance Controller", "Viewer"]
    )
    object_key: Mapped[str] = mapped_column(String(240), default="")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tags: Mapped[list] = mapped_column(JSONType, default=list)


class KnowledgeChunk(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "knowledge_chunks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(String(36), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding_vector: Mapped[list] = mapped_column(JSONType, default=list)


class CompanyPolicy(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "company_policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    policy_code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    department: Mapped[str] = mapped_column(String(80), default="All")
    rule_description: Mapped[str] = mapped_column(Text, nullable=False)
    threshold_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    requires_human_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class StandardOperatingProcedure(Base, TimestampMixin, SoftDeleteMixin, OrgScopedMixin):
    __tablename__ = "standard_operating_procedures"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    sop_code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    department: Mapped[str] = mapped_column(String(80), nullable=False)
    steps: Mapped[list] = mapped_column(JSONType, default=list)
    owner_agent: Mapped[str] = mapped_column(String(80), default="master_orchestrator")


class WorkflowMemory(Base, TimestampMixin, OrgScopedMixin):
    __tablename__ = "workflow_memory"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    workflow_id: Mapped[str] = mapped_column(String(36), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    lessons_learned: Mapped[list] = mapped_column(JSONType, default=list)
    entities_json: Mapped[dict] = mapped_column(JSONType, default=dict)
    embedding_vector: Mapped[list] = mapped_column(JSONType, default=list)

