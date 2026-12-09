"""Command-line interface for BODY OF SECRETS."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from body_of_secrets import __version__
from body_of_secrets.archive import Archive
from body_of_secrets.brain import Engine
from body_of_secrets.expert import build_default_expert
from body_of_secrets.language import NGramModel
from body_of_secrets.memory import Memory
from body_of_secrets.music.cli import main as music_main
from body_of_secrets.neural import demo_hopfield, demo_xor
from body_of_secrets.scouting.cleaning import clean_directory


def _cmd_ask(args: argparse.Namespace) -> int:
    archive = Archive(args.db) if args.db else Archive()
    engine = Engine(archive=archive, expert=build_default_expert())

    answer = engine.ask(
        args.question,
        mode=args.mode,
        subject=args.subject,
        use_archive=not args.no_archive,
    )

    if args.json:
        print(json.dumps({
            "question": answer.question,
            "mode": answer.mode,
            "answer": answer.answer,
            "subject": answer.subject,
            "truth_status": answer.truth_status,
            "evidence": [{"tag": e.tag, "count": e.count} for e in answer.evidence],
            "sources": answer.sources,
            "classical": answer.classical,
            "version": answer.version,
        }, indent=2))
    else:
        print(f"Mode: {answer.mode}  |  Classical: {answer.classical}")
        if answer.subject:
            print(f"Subject: {answer.subject}")
        print(f"Truth status: {answer.truth_status}")
        if answer.sources:
            print("Sources:", "; ".join(answer.sources))
        print()
        print(answer.answer)
        if answer.evidence:
            print()
            print("Evidence tags:", ", ".join(f"{e.tag}×{e.count}" for e in answer.evidence))
    archive.close()
    return 0


def _cmd_import(args: argparse.Namespace) -> int:
    archive = Archive(args.db)
    path = Path(args.path)
    if path.is_symlink():
        print(f"Refusing to import symlink: {path}", file=sys.stderr)
        archive.close()
        return 1

    if path.is_file():
        # Resolve once and reject paths that resolve somewhere unexpected.
        resolved = path.resolve(strict=True)
        if not resolved.is_file():
            print(f"Refusing to import non-regular file: {path}", file=sys.stderr)
            archive.close()
            return 1
        doc_id = archive.import_text_file(resolved, source=args.source or str(path))
        print(f"Imported file → {doc_id}")
    elif path.is_dir():
        count = 0
        root = path.resolve(strict=True)
        for f in sorted(root.rglob("*")):
            # Do not ingest symlinks (including links that resolve outside the import root).
            if f.is_symlink() or not f.is_file():
                continue
            try:
                resolved = f.resolve(strict=True)
                if not resolved.is_relative_to(root):
                    continue
            except (OSError, RuntimeError):
                continue
            if resolved.suffix.lower() in {".txt", ".md", ".rst", ".text"}:
                doc_id = archive.import_text_file(resolved, source=args.source or str(f))
                print(f"  {f.name} → {doc_id}")
                count += 1
        print(f"Imported {count} documents.")
    else:
        print(f"Path not found: {path}", file=sys.stderr)
        archive.close()
        return 1
    print(f"Archive now contains {archive.count()} document(s).")
    archive.close()
    return 0


def _cmd_clean(args: argparse.Namespace) -> int:
    results = clean_directory(
        args.source_dir,
        args.output_dir,
        review_dir=args.review_dir,
        iterations=args.iterations,
        max_file_bytes=args.max_file_bytes,
        apply_em_corrections=args.apply_em_corrections,
    )
    accepted = sum(
        1 for result in results for edit in result.edits
        if edit.get("kind") == "em_ocr_correction"
    )
    reviews = sum(
        1 for result in results for proposal in result.proposals
        if proposal.action == "REVIEW"
    )
    print(f"Cleaned {len(results)} text file(s).")
    print(f"High-confidence EM corrections: {accepted}")
    print(f"Review proposals: {reviews}")
    print(f"Manifest: {Path(args.output_dir) / 'cleaning_manifest.json'}")
    return 0


def _cmd_search(args: argparse.Namespace) -> int:
    archive = Archive(args.db)
    hits = archive.search(args.query, limit=args.limit)
    if not hits:
        print("No hits.")
    for h in hits:
        print(f"[{h.score:.3f}] {h.title}  ({h.source})")
        print(f"         {h.snippet}")
        print()
    archive.close()
    return 0


def _cmd_memory(args: argparse.Namespace) -> int:
    mem = Memory()
    if args.action == "put":
        mem.put(args.key, args.value, source="cli")
        print(f"Stored: {args.key}")
    elif args.action == "get":
        entry = mem.get(args.key)
        if entry:
            print(json.dumps({"key": entry.key, "value": entry.value, "source": entry.source}, indent=2))
        else:
            print("Not found.")
            mem.close()
            return 1
    elif args.action == "list":
        for k in mem.list_keys():
            print(k)
    elif args.action == "search":
        for e in mem.search(args.key):
            print(f"{e.key}: {e.value}")
    mem.close()
    return 0


def _cmd_ngram(args: argparse.Namespace) -> int:
    model = NGramModel(n=args.n, level=args.level)
    if args.train:
        path = Path(args.train)
        if path.is_file():
            model.train_file(path)
        else:
            model.train([args.train])
        print(f"Trained {args.n}-gram ({args.level}) model. Vocab size: {len(model.vocab)}")
    if args.generate:
        print(model.generate(length=args.length, seed=args.seed))
    if args.prefix:
        conts = model.most_likely_continuations(args.prefix, k=5)
        for tok, p in conts:
            print(f"  {tok!r:20s}  p={p:.4f}")
    return 0


def _cmd_neural(args: argparse.Namespace) -> int:
    if args.demo == "hopfield":
        print(demo_hopfield())
    elif args.demo == "mlp":
        print(demo_xor())
    else:
        print("Unknown demo. Choose: hopfield | mlp")
        return 1
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    archive = Archive(args.db)
    print(f"BODY OF SECRETS v{__version__}")
    print(f"Archive documents : {archive.count()}")
    print(f"Archive DB        : {archive.db_path}")
    mem = Memory()
    print(f"Memory keys       : {len(mem.list_keys())}")
    mem.close()
    archive.close()
    print("Classical components: Archive, Memory, Expert, NGram, Hopfield, MLP — available")
    return 0


def _cmd_music(args: argparse.Namespace) -> int:
    return music_main(args.music_args)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="body-of-secrets",
        description="BODY OF SECRETS — Classical Intelligence & Language Architecture",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--db", default="data/archive.db", help="Path to archive SQLite DB")

    sub = parser.add_subparsers(dest="command")

    p_ask = sub.add_parser("ask", help="Ask a question (classical-first)")
    p_ask.add_argument("question", help="The question to ask")
    p_ask.add_argument("-m", "--mode", default="CLASSICAL",
                       choices=["AUTO", "CLASSICAL", "RESEARCH", "ARCHIVE", "AUDIT", "HYBRID"])
    p_ask.add_argument("-s", "--subject", default=None)
    p_ask.add_argument("--no-archive", action="store_true")
    p_ask.add_argument("--json", action="store_true")
    p_ask.set_defaults(func=_cmd_ask)

    p_imp = sub.add_parser("import", help="Import documents into the Archive")
    p_imp.add_argument("path", help="File or directory to import")
    p_imp.add_argument("--source", default=None)
    p_imp.set_defaults(func=_cmd_import)

    p_clean = sub.add_parser("clean", help="Conservatively clean a text corpus into a new directory")
    p_clean.add_argument("source_dir", help="Immutable raw text corpus directory")
    p_clean.add_argument("output_dir", help="New cleaned output directory")
    p_clean.add_argument("--review-dir", default=None, help="Optional JSONL review queue directory")
    p_clean.add_argument("--iterations", type=int, default=12, help="Corpus-local EM iterations")
    p_clean.add_argument("--max-file-bytes", type=int, default=25 * 1024 * 1024,
                         help="Reject larger individual files before processing")
    p_clean.add_argument("--apply-em-corrections", action="store_true",
                         help="Apply high-confidence EM proposals (review-only by default)")
    p_clean.set_defaults(func=_cmd_clean)

    p_search = sub.add_parser("search", help="BM25 search over the Archive")
    p_search.add_argument("query")
    p_search.add_argument("-n", "--limit", type=int, default=5)
    p_search.set_defaults(func=_cmd_search)

    p_mem = sub.add_parser("memory", help="Key-value associative memory")
    p_mem.add_argument("action", choices=["put", "get", "list", "search"])
    p_mem.add_argument("key", nargs="?", default="")
    p_mem.add_argument("value", nargs="?", default="")
    p_mem.set_defaults(func=_cmd_memory)

    p_ng = sub.add_parser("ngram", help="Classical n-gram language model")
    p_ng.add_argument("--train", help="File path or raw text to train on")
    p_ng.add_argument("--n", type=int, default=3)
    p_ng.add_argument("--level", choices=["word", "char", "token"], default="word")
    p_ng.add_argument("--generate", action="store_true")
    p_ng.add_argument("--length", type=int, default=40)
    p_ng.add_argument("--seed", default=None)
    p_ng.add_argument("--prefix", default=None)
    p_ng.set_defaults(func=_cmd_ngram)

    p_nn = sub.add_parser("neural", help="Run classical neural demos")
    p_nn.add_argument("demo", choices=["hopfield", "mlp"])
    p_nn.set_defaults(func=_cmd_neural)

    p_music = sub.add_parser("music", help="Symbolic music encoding, training, prediction and snapshots")
    p_music.add_argument("music_args", nargs=argparse.REMAINDER)
    p_music.set_defaults(func=_cmd_music)

    p_st = sub.add_parser("status", help="Show system status")
    p_st.set_defaults(func=_cmd_status)

    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 1
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
