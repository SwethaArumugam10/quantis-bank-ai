from sqlalchemy import select

from app.agents.exception_agent import ExceptionAgent
from app.models.operations import ExceptionRecord
from tests.test_trade_agent import FakeLLM, FakeRetriever, _add_trade


class FakeInvestigator:
    def __init__(self, findings, tools_used):
        self.findings = findings
        self.tools_used = tools_used
        self.calls = []

    def investigate(self, trade_id, failing):
        self.calls.append((trade_id, failing))
        return self.findings, self.tools_used


def test_exception_agent_uses_investigation_findings(db_session):
    trade = _add_trade(db_session, counterparty="ShadyCo Ltd")
    failing = [
        {
            "name": "counterparty_approved",
            "status": "fail",
            "detail": "Counterparty is not on the approved list",
        }
    ]
    investigator = FakeInvestigator(
        "Trade is EXCEPTION; no matching SSI exists.", ["get_trade", "get_trade_payment"]
    )
    agent = ExceptionAgent(
        db_session, FakeRetriever(), FakeLLM(), investigator=investigator
    )

    result = agent.run(
        {
            "trade_id": str(trade.id),
            "stage": "verification",
            "checks": failing,
            "explanation": "Initial explanation",
        }
    )

    record = db_session.scalar(select(ExceptionRecord))
    assert investigator.calls == [(str(trade.id), failing)]
    assert record.explanation == (
        "Initial explanation\n\n"
        "Investigation: Trade is EXCEPTION; no matching SSI exists."
    )
    assert result["outcome"] == "EXCEPTION_OPEN"
    assert result["events"][-1] == (
        "investigated tools=['get_trade', 'get_trade_payment']"
    )


def test_exception_agent_keeps_existing_explanation_without_findings(db_session):
    trade = _add_trade(db_session, counterparty="ShadyCo Ltd")
    investigator = FakeInvestigator("", [])
    agent = ExceptionAgent(
        db_session, FakeRetriever(), FakeLLM(), investigator=investigator
    )

    agent.run(
        {
            "trade_id": str(trade.id),
            "stage": "verification",
            "checks": [
                {
                    "name": "counterparty_approved",
                    "status": "fail",
                    "detail": "Counterparty is not on the approved list",
                }
            ],
            "explanation": "Initial explanation",
        }
    )

    record = db_session.scalar(select(ExceptionRecord))
    assert record.explanation == "Initial explanation"
    assert len(investigator.calls) == 1
