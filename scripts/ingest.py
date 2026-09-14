"""Load a tenant's business knowledge into the retrieval database.

Until this existed there was no supported way to put anything into the knowledge
base, which is why the bot deflected every question and told customers it had no
confirmed information. It was not hallucinating and it was not broken: the
knowledge_base table was empty, and the only code that wrote to it was a
verification script that deleted its own rows afterwards.

Write each topic as a markdown file whose first line is an Arabic heading:

    # التوصيل والشحن

    التوصيل متاح لجميع محافظات مصر. تكلفة التوصيل داخل القاهرة والجيزة 35 جنيه…

The heading becomes the document's title. That matters more than it looks: the
title is embedded into every chunk alongside the text, and it is what lets a
customer's wording find the right passage — the delivery text never contains the
word "الشحن", so "الشحن بكام؟" only reaches it because the title carries it.

Re-running is safe. A document is replaced by title, not appended, so editing a
file and importing again updates it instead of leaving two competing copies.

    .venv/bin/python scripts/ingest.py knowledge/
    .venv/bin/python scripts/ingest.py knowledge/ --dry-run
    .venv/bin/python scripts/ingest.py knowledge/ --tenant acme --prune
"""

import argparse
import asyncio
import os
import pathlib
import sys

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

VENV_PY = PROJECT_ROOT / ".venv" / "bin" / "python"
if VENV_PY.exists() and pathlib.Path(sys.executable).resolve() != VENV_PY.resolve():
    try:
        import asyncpg  # noqa: F401
    except ImportError:
        os.execv(
            str(VENV_PY),
            [str(VENV_PY), str(pathlib.Path(__file__).resolve()), *sys.argv[1:]],
        )

DEFAULT_SOURCE = PROJECT_ROOT / "knowledge"


class _Unreadable(Exception):
    """A knowledge file could not be read as text, with a reason worth printing."""


def _read(path: pathlib.Path) -> str:
    """Read a knowledge file as UTF-8 text.

    Arabic content often arrives from Windows tooling, where a price list may be
    saved in a legacy codepage rather than UTF-8. That is a per-file problem, not
    a reason to abandon the import, so it is converted into one line of report
    rather than a traceback that stops everything.

    Raises:
        _Unreadable: If the file cannot be read or is not UTF-8 text.
    """
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise _Unreadable(
            "not UTF-8 text. Re-save the file as UTF-8 (in most editors, "
            "'Save with encoding') and import again."
        ) from None
    except OSError as exc:
        raise _Unreadable(f"could not be read: {exc}") from exc


def _parse_args() -> argparse.Namespace:
    """Read the command line."""
    # Imported here rather than at module level: this file re-execs itself into
    # the venv before any application import can succeed, and the parser is the
    # first thing that needs one. The dialect list comes from the same constant
    # the reply path uses, so the two cannot drift.
    from app.services.prompts import DIALECT_GUIDELINES

    parser = argparse.ArgumentParser(
        description="Load markdown/text files into a tenant's knowledge base.",
        epilog=(
            "Re-running replaces each document by title rather than appending, "
            "so it is safe to edit a file and import again."
        ),
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=pathlib.Path,
        default=[DEFAULT_SOURCE],
        help=f"Files or directories to import (default: {DEFAULT_SOURCE.name}/)",
    )
    parser.add_argument(
        "--tenant",
        default=None,
        help="Tenant slug to load into. Defaults to the configured default tenant.",
    )
    parser.add_argument(
        "--name",
        default=None,
        help="Display name for a tenant this run creates. This is the business "
        "name the reply prompt uses, so a slug left here has the bot introducing "
        "itself as 'demo-coffee'. Ignored for an existing tenant.",
    )
    parser.add_argument(
        "--dialect",
        default="egyptian",
        choices=sorted(DIALECT_GUIDELINES),
        help="Reply dialect for a tenant this run creates. Ignored for one that "
        "already exists — change that tenant's own dialect instead, or replies "
        "silently keep the old one.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report what would be imported and how it chunks, without calling "
        "any provider or writing anything.",
    )
    parser.add_argument(
        "--prune",
        action="store_true",
        help="After importing, delete this tenant's documents whose titles were "
        "not part of this run. Use after renaming a heading, which leaves the "
        "old title behind. Lists them without the flag.",
    )
    return parser.parse_args()


async def main() -> int:
    args = _parse_args()

    from sqlalchemy import delete, func, select

    from app.core.config import settings
    from app.core.database import async_session_factory, init_db
    from app.models.document import Document
    from app.models.knowledge_base import KnowledgeBase
    from app.models.tenant import Tenant
    from app.services.rag import (
        chunk_text,
        discover_documents,
        document_title,
    )
    from app.services.documents import save_document
    from app.services.tenants import (
        get_or_create_default_tenant,
        get_or_create_tenant,
    )

    documents = discover_documents(args.paths)
    if not documents:
        print(f"no .md or .txt files found in: {', '.join(str(p) for p in args.paths)}")
        return 1

    slug = args.tenant or settings.default_tenant_slug
    await init_db()
    async with async_session_factory() as session:
        # A dry run resolves the tenant but must not create one. Its help text
        # promises it writes nothing, and a tenant row is a write — the first
        # version committed one here and then reported that nothing was written.
        if args.dry_run:
            existing = (
                await session.execute(select(Tenant).where(Tenant.slug == slug))
            ).scalar_one_or_none()
            tenant_id = existing.id if existing else None
            tenant_name = existing.name if existing else f"(would create: {slug})"
        # The default tenant is fetched through the same helper the application
        # uses, so that creating it here gives it the name the app would have
        # given it. Creating it directly from the slug would name it "default",
        # and this is the one path that runs before the app ever has.
        elif args.tenant:
            tenant = await get_or_create_tenant(
                session, args.tenant, name=args.name, dialect=args.dialect
            )
            await session.commit()
            tenant_id, tenant_name = tenant.id, tenant.name
        else:
            tenant = await get_or_create_default_tenant(session)
            await session.commit()
            tenant_id, tenant_name = tenant.id, tenant.name

    # Printed before anything is written, so the destination is never in doubt.
    print(f"tenant:   {tenant_name} ({slug})")
    print(f"tenant id: {tenant_id}")
    print(f"embedding: {settings.embedding_provider}:{settings.embedding_model}")
    print(f"documents: {len(documents)}\n")

    if args.dry_run:
        # chunk_text is local, so a dry run costs nothing and shows the real
        # chunking rather than an estimate of it.
        total = 0
        blank: list[str] = []
        for path in documents:
            try:
                text = _read(path)
            except _Unreadable as exc:
                print(f"  {path.name:<28} UNREADABLE — {exc}")
                continue
            chunks = chunk_text(text)
            total += len(chunks)
            title = document_title(path, text)
            if not chunks:
                blank.append(path.name)
            print(f"  {path.name:<28} {title[:40]:<42} {len(chunks):>3} chunks")
        print(f"\n{total} chunk(s) would be embedded. Nothing was written.")
        if blank:
            # ingest_document returns before its delete when there is nothing to
            # store, so a blank file is a no-op: whatever that title held before
            # stays exactly as it was.
            print(f"  note: {', '.join(blank)} produced no chunks — nothing to store")
        return 0

    print("importing...")
    seen_titles: set[str] = set()
    failures: list[tuple[str, str]] = []
    for path in documents:
        try:
            text = _read(path)
            title = document_title(path, text)
            async with async_session_factory() as session:
                # save_document writes the documents row (the source of truth
                # the portal edits) and rebuilds this title's chunks, so the
                # CLI import and the portal converge on one copy of each
                # document instead of two that drift.
                await save_document(
                    session,
                    tenant_id,
                    title,
                    text,
                    status="published",
                    source="ingest",
                )
                chunks = (
                    await session.execute(
                        select(func.count())
                        .select_from(KnowledgeBase)
                        .where(
                            KnowledgeBase.tenant_id == tenant_id,
                            KnowledgeBase.title == title,
                        )
                    )
                ).scalar_one()
        except Exception as exc:
            # Reported and carried on: one bad document should not stop the
            # rest, but it must not pass silently either. Catching here rather
            # than only around the provider call covers the file itself — a
            # price list saved by a Windows tool in a legacy Arabic codepage is
            # not valid UTF-8, and that is not a reason to import nothing.
            failures.append((path.name, f"{type(exc).__name__}: {exc}"))
            print(f"  FAILED {path.name}: {type(exc).__name__}: {exc}")
            continue
        if not chunks:
            # A blank document saves no chunks, so the previous version of
            # this title survives in the index. Not counting it as seen makes
            # that show up as stale below, which is the honest reading: this
            # file no longer feeds its title, and the content still in the
            # database came from an older version.
            print(f"  {path.name:<28} {title[:40]:<42}   0 chunks (blank — ignored)")
            continue
        seen_titles.add(title)
        print(f"  {path.name:<28} {title[:40]:<42} {chunks:>3} chunks")

    # Titles this tenant holds that the run did not touch — in the documents
    # table (what the portal edits) or the chunk index (what the bot reads;
    # rows ingested before the documents table existed live only here). After
    # a heading is renamed the old title keeps competing for the same
    # retrieval slots as the document that replaced it.
    async with async_session_factory() as session:
        stored_doc_titles = set(
            (
                await session.execute(
                    select(Document.title).where(Document.tenant_id == tenant_id)
                )
            )
            .scalars()
            .all()
        )
        stored_chunk_titles = set(
            (
                await session.execute(
                    select(KnowledgeBase.title)
                    .where(KnowledgeBase.tenant_id == tenant_id)
                    .distinct()
                )
            )
            .scalars()
            .all()
        )
    stale = sorted((stored_doc_titles | stored_chunk_titles) - seen_titles)

    if stale:
        print(f"\n{len(stale)} document(s) in this tenant were not part of this run:")
        for title in stale:
            print(f"  - {title}")
        if args.prune:
            async with async_session_factory() as session:
                await session.execute(
                    delete(Document).where(
                        Document.tenant_id == tenant_id,
                        Document.title.in_(stale),
                    )
                )
                await session.execute(
                    delete(KnowledgeBase).where(
                        KnowledgeBase.tenant_id == tenant_id,
                        KnowledgeBase.title.in_(stale),
                    )
                )
                await session.commit()
            print(f"  pruned {len(stale)} document(s)")
        else:
            print(
                "  Left in place. Re-run with --prune to remove them, or the old\n"
                "  copy will keep competing with the new one for retrieval."
            )

    async with async_session_factory() as session:
        chunks = (
            await session.execute(
                select(func.count())
                .select_from(KnowledgeBase)
                .where(KnowledgeBase.tenant_id == tenant_id)
            )
        ).scalar_one()

    print(f"\n{chunks} chunk(s) now stored for {slug}")

    if failures:
        print(f"\n{len(failures)} document(s) failed:")
        for name, error in failures:
            print(f"  {name}: {error}")
        return 1
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
