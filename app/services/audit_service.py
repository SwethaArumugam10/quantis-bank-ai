import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit import AuditEvent
from app.utils.correlation import get_correlation_id

_STATUS_VALUE = re.compile(r"^[A-Z][A-Z0-9_]{0,39}$")
_REASON_CODE = re.compile(r"^[a-z][a-z0-9_]{0,59}$")
_STAGE_CODE = re.compile(r"^[a-z][a-z0-9_-]{0,29}$")
_CATEGORY_CODE = re.compile(r"^[A-Z][A-Z0-9_]{0,39}$")
_MODEL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,255}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_ID_KEY = re.compile(r"^[a-z][a-z0-9_]*_id$")
_STATUS_KEY = re.compile(r"^[a-z][a-z0-9_]*_status$")


def _validated_details(
    details: dict[str, str | uuid.UUID] | None,
) -> dict[str, str] | None:
    if details is None:
        return None
    if not isinstance(details, dict):
        raise ValueError("Audit details must be a mapping of safe scalar values")

    safe_details: dict[str, str] = {}
    for key, value in details.items():
        if not isinstance(key, str):
            raise ValueError("Audit detail keys must be strings")
        if key == "reason":
            if not isinstance(value, str) or not _REASON_CODE.fullmatch(value):
                raise ValueError("Audit reason must be a lowercase reason code")
            safe_details[key] = value
        elif key == "status" or _STATUS_KEY.fullmatch(key):
            if not isinstance(value, str) or not _STATUS_VALUE.fullmatch(value):
                raise ValueError("Audit status must be an uppercase status code")
            safe_details[key] = value
        elif key == "stage":
            if not isinstance(value, str) or not _STAGE_CODE.fullmatch(value):
                raise ValueError("Audit stage must be a lowercase stage code")
            safe_details[key] = value
        elif key == "category":
            if not isinstance(value, str) or not _CATEGORY_CODE.fullmatch(value):
                raise ValueError("Audit category must be an uppercase category code")
            safe_details[key] = value
        elif key == "severity":
            if not isinstance(value, str) or value not in {"HIGH", "MEDIUM", "LOW"}:
                raise ValueError("Audit severity must be a known severity code")
            safe_details[key] = value
        elif key == "llm_model":
            if not isinstance(value, str) or not _MODEL_ID.fullmatch(value):
                raise ValueError("Audit LLM model must be a short model identifier")
            safe_details[key] = value
        elif key == "sha256":
            if not isinstance(value, str) or not _SHA256.fullmatch(value):
                raise ValueError("Audit SHA-256 must be a 64-character hexadecimal digest")
            safe_details[key] = value
        elif key == "thread_id":
            if not isinstance(value, str):
                raise ValueError("Audit thread IDs must be namespaced UUIDs")
            namespace, separator, identifier = value.partition(":")
            if not separator or not _STAGE_CODE.fullmatch(namespace):
                raise ValueError("Audit thread IDs must be namespaced UUIDs")
            try:
                safe_details[key] = f"{namespace}:{uuid.UUID(identifier)}"
            except ValueError as exc:
                raise ValueError("Audit thread IDs must be namespaced UUIDs") from exc
        elif _ID_KEY.fullmatch(key):
            if not isinstance(value, (str, uuid.UUID)):
                raise ValueError("Audit IDs must be UUIDs")
            try:
                safe_details[key] = str(uuid.UUID(str(value)))
            except ValueError as exc:
                raise ValueError("Audit IDs must be UUIDs") from exc
        else:
            raise ValueError(
                "Audit details may contain only IDs, statuses, and reason codes"
            )
    return safe_details


class AuditService:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def record(
        db: Session,
        action: str,
        entity_type: str,
        entity_id: str,
        actor: str = "system",
        from_status: str | None = None,
        to_status: str | None = None,
        details: dict[str, str | uuid.UUID] | None = None,
    ) -> None:
        """Add an audit row without committing.

        Details allow only identifiers, hashes, status codes, and short reason codes.
        """
        db.add(
            AuditEvent(
                correlation_id=get_correlation_id(),
                actor=actor,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                from_status=from_status,
                to_status=to_status,
                details=_validated_details(details),
            )
        )

    def list(
        self,
        entity_type: str | None = None,
        entity_id: str | None = None,
        correlation_id: str | None = None,
        action: str | None = None,
        limit: int = 50,
        offset: int = 0,
        ascending: bool = False,
    ) -> list[AuditEvent]:
        statement = select(AuditEvent).order_by(
            AuditEvent.id.asc() if ascending else AuditEvent.id.desc()
        )
        for column, value in (
            (AuditEvent.entity_type, entity_type),
            (AuditEvent.entity_id, entity_id),
            (AuditEvent.correlation_id, correlation_id),
            (AuditEvent.action, action),
        ):
            if value:
                statement = statement.where(column == value)
        return list(self.db.scalars(statement.limit(limit).offset(offset)))
