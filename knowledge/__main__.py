"""CLI: ``python -m knowledge build`` | ``python -m knowledge search "query"``."""

import argparse

from knowledge.kb import KnowledgeBase


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m knowledge")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build", help="read trusted documents and write the chunk index")
    search = sub.add_parser("search", help="search the index")
    search.add_argument("query")
    search.add_argument("-k", type=int, default=5)
    args = parser.parse_args()

    if args.command == "build":
        kb, problems = KnowledgeBase.build()
        print(f"Indexed {len(kb.chunks)} chunks from {len({c.source_id for c in kb.chunks})} source(s).")
        for problem in problems:
            print("  note:", problem)
    else:
        for hit in KnowledgeBase.load().search(args.query, k=args.k):
            print(f"[{hit.score:.3f}] {hit.citation}\n    {hit.text[:300]!r}\n")


if __name__ == "__main__":
    main()
