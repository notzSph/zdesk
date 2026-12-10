from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class CreateRecordRequest:
    title: str
    summary: str
    record_type: str
    project_id: str | None
    due_on: str | None

    @classmethod
    def from_payload(cls, payload: dict, valid_types: set[str]) -> "CreateRecordRequest":
        title = required_text(payload, "title", max_length=120)
        summary = required_text(payload, "summary", max_length=1000)
        record_type = payload.get("record_type", "note")
        project_id = payload.get("project_id") or None
        due_on = payload.get("due_on") or None

        if record_type not in valid_types:
            raise ValueError("Choose a valid record type")
        if project_id is not None and not isinstance(project_id, str):
            raise ValueError("Project must be a valid selection")
        if due_on is not None:
            try:
                date.fromisoformat(due_on)
            except (TypeError, ValueError) as exc:
                raise ValueError("Due date must use YYYY-MM-DD") from exc

        return cls(title, summary, record_type, project_id, due_on)


@dataclass(frozen=True)
class UpdateRecordRequest:
    status: str

    @classmethod
    def from_payload(cls, payload: dict, valid_statuses: set[str]) -> "UpdateRecordRequest":
        status = payload.get("status")
        if status not in valid_statuses:
            raise ValueError("Choose open, waiting, or done")
        return cls(status=status)


def required_text(payload: dict, key: str, max_length: int) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key.replace('_', ' ').capitalize()} is required")

    value = value.strip()
    if len(value) > max_length:
        raise ValueError(f"{key.replace('_', ' ').capitalize()} is too long")

    return value
