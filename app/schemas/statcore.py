from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class StatCoreBrandRead(BaseModel):
    name: str
    tagline: str
    summary: str


class StatCoreHeroMetricRead(BaseModel):
    label: str
    value: str
    note: str | None = None


class StatCoreDifferentialRead(BaseModel):
    title: str
    description: str


class StatCoreModelCatalogItemRead(BaseModel):
    id: int
    name: str
    label: str
    category: str
    mode: str
    stage: str
    what_it_does: str
    expected_input: str
    expected_output: str


class StatCoreSimulationImpactRead(BaseModel):
    model_id: int
    model_name: str
    expected_signal: str
    score_delta: str


class StatCoreSimulationStepRead(BaseModel):
    step: int
    minute: str
    title: str
    payload: str
    normalized_state: str
    expected_outcome: str
    agent_focus: str
    impacts: list[StatCoreSimulationImpactRead] = Field(default_factory=list)


class StatCoreCTARead(BaseModel):
    title: str
    description: str
    button_label: str


class StatCoreLandingRead(BaseModel):
    brand: StatCoreBrandRead
    hero_metrics: list[StatCoreHeroMetricRead] = Field(default_factory=list)
    differentiators: list[StatCoreDifferentialRead] = Field(default_factory=list)
    models: list[StatCoreModelCatalogItemRead] = Field(default_factory=list)
    simulation: list[StatCoreSimulationStepRead] = Field(default_factory=list)
    cta: StatCoreCTARead


class StatCoreAccessRequestCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=160)
    company: str = Field(min_length=2, max_length=120)
    team: str | None = Field(default=None, max_length=120)
    message: str | None = Field(default=None, max_length=600)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip()
        if "@" not in normalized or "." not in normalized.split("@")[-1]:
            raise ValueError("Informe um email válido.")
        return normalized


class StatCoreAccessRequestResponse(BaseModel):
    ok: bool = True
    summary: str
