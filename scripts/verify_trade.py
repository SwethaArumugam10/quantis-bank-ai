import json
import sys
from app.agents.trade_agent import TradeVerificationAgent
from app.db.session import SessionLocal
from app.rag.embedder import TitanEmbedder
from app.rag.llm import NovaClient
from app.rag.retriever import Retriever
from app.rag.vector_store import OpenSearchVectorStore
from app.utils.logging import setup_logging

def main():
    setup_logging()
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m scripts.verify_trade <trade_id>")
    with SessionLocal() as db:
        retriever = Retriever(TitanEmbedder(), OpenSearchVectorStore())
        graph = TradeVerificationAgent(db, retriever, NovaClient()).build()
        result = graph.invoke({"trade_id": sys.argv[1]})
    print(json.dumps({k: result.get(k) for k in ("new_status", "checks", "explanation")}, indent=2))

if __name__ == "__main__":
    main()