from app.models.audit import AuditEvent


def test_audit_event_ids_are_sequential(db_session):
    events = [
        AuditEvent(
            correlation_id="request_1234",
            actor="agent:workflow",
            action="trade.checked",
            entity_type="trade",
            entity_id="trade-1",
        )
        for _ in range(2)
    ]
    db_session.add_all(events)
    db_session.commit()

    assert events[0].id is not None
    assert events[1].id == events[0].id + 1
