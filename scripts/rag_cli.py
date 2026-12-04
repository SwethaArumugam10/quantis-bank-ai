import argparse
import pathlib
from app.rag.embedder import TitanEmbedder
from app.rag.ingest import IngestionPipeline
from app.rag.retriever import Retriever
from app.rag.vector_store import OpenSearchVectorStore
from app.utils.logging import setup_logging

def main():
    setup_logging()
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init", help="create the index")
    ing = sub.add_parser("ingest", help="ingest every .txt file in a folder")
    ing.add_argument("folder")
    q = sub.add_parser("search", help="search the index")
    q.add_argument("query")
    q.add_argument("--k", type=int, default=3)
    q.add_argument("--type", default=None)
    args = parser.parse_args()

    store = OpenSearchVectorStore()
    if args.cmd == "init":
        store.ensure_index()
        print("Index ready.")
    elif args.cmd == "ingest":
        store.ensure_index()
        pipeline = IngestionPipeline(TitanEmbedder(), store)
        for path in sorted(pathlib.Path(args.folder).glob("*.txt")):
            doc_type = path.stem.split("__")[0]
            n = pipeline.ingest(path.stem, path.stem, doc_type, path.read_text(encoding="utf-8"), str(path))
            print(f"{path.name}: {n} chunk(s), type={doc_type}")
    else:
        hits = Retriever(TitanEmbedder(), store).retrieve(args.query, k=args.k, doc_type=args.type)
        if not hits:
            print("No results.")
        for h in hits:
            print(f"\nscore={h.score:.3f}  doc={h.metadata['doc_id']}  chunk={h.metadata['chunk_index']}")
            print(h.text[:300])

if __name__ == "__main__":
    main()