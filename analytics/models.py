
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ConditionDefinition:
    condition_id: str
    name: str
    expression: dict[str, Any]
    description: str = ""
    active: bool = True

    def validate(self):
        if not self.condition_id:
            raise ValueError("condition_id é obrigatório.")
        if not self.name:
            raise ValueError("name é obrigatório.")
        if not isinstance(self.expression, dict) or not self.expression:
            raise ValueError("expression deve ser um dicionário não vazio.")


@dataclass
class FormulaDefinition:
    formula_id: str
    name: str
    expression: dict[str, Any]
    description: str = ""
    unit: str | None = None
    active: bool = True

    def validate(self):
        if not self.formula_id:
            raise ValueError("formula_id é obrigatório.")
        if not self.name:
            raise ValueError("name é obrigatório.")
        if not isinstance(self.expression, dict) or not self.expression:
            raise ValueError("expression deve ser um dicionário não vazio.")


@dataclass
class IndicatorDefinition:
    indicator_id: str
    name: str
    formula_id: str
    aggregation: str = "mean"
    description: str = ""
    unit: str | None = None
    active: bool = True

    def validate(self):
        if not self.indicator_id:
            raise ValueError("indicator_id é obrigatório.")
        if not self.name:
            raise ValueError("name é obrigatório.")
        if not self.formula_id:
            raise ValueError("formula_id é obrigatório.")

        allowed = {
            "mean", "sum", "min", "max",
            "count", "first", "last", "std",
            "duration"
        }

        if self.aggregation not in allowed:
            raise ValueError(
                f"Agregação inválida: {self.aggregation}"
            )


@dataclass
class StudyDefinition:
    study_id: str
    name: str
    version: str = "1.0.0"
    description: str = ""
    condition_ids: list[str] = field(default_factory=list)
    formula_ids: list[str] = field(default_factory=list)
    indicator_ids: list[str] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=dict)
    active: bool = True

    def validate(self):
        if not self.study_id:
            raise ValueError("study_id é obrigatório.")
        if not self.name:
            raise ValueError("name é obrigatório.")

        if not isinstance(self.config, dict):
            raise ValueError("config deve ser um dicionário.")
