import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.database.connection import SessionLocal, initialize_database
from app.database.models import Policy, PolicyChunk
from app.services.embedding_service import EmbeddingService

DEFAULT_POLICY_FILE = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "policies"
    / "FICTIONAL_SAMPLE_BANKING_POLICY.md"
)


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("Policy file must start with a simple --- frontmatter block")
    try:
        end_index = lines.index("---", 1)
    except ValueError as exc:
        raise ValueError("Policy frontmatter closing --- line was not found") from exc

    metadata: dict[str, str] = {}
    for line in lines[1:end_index]:
        if not line.strip() or line.strip().startswith("#"):
            continue
        if ":" not in line:
            raise ValueError(f"Invalid frontmatter line: {line!r}")
        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip()
    return metadata, "\n".join(lines[end_index + 1 :])


def split_policy_sections(markdown_body: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    current_section: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer, current_section
        if current_section is not None:
            content = "\n".join(buffer).strip()
            if content:
                sections.append((current_section, content))
        buffer = []

    for line in markdown_body.splitlines():
        if line.startswith("## "):
            flush()
            current_section = line.removeprefix("## ").strip()
        elif current_section is not None:
            buffer.append(line)
    flush()

    if not sections:
        raise ValueError("No level-two markdown sections were found in the policy file")
    return sections


def load_policy_file(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    metadata, body = parse_frontmatter(text)
    required = {"document_name", "version", "title", "document_type"}
    missing = sorted(required - metadata.keys())
    if missing:
        raise ValueError(f"Missing policy frontmatter keys: {', '.join(missing)}")
    return {
        "document_name": metadata["document_name"],
        "version": metadata["version"],
        "title": metadata["title"],
        "document_type": metadata["document_type"],
        "sections": split_policy_sections(body),
    }


def upsert_policy_and_chunks(policy_data: dict[str, Any]) -> dict[str, int]:
    with SessionLocal() as session:
        with session.begin():
            policy = session.scalar(
                select(Policy).where(
                    Policy.document_name == policy_data["document_name"],
                    Policy.version == policy_data["version"],
                )
            )
            policy_values = {
                "title": policy_data["title"],
                "description": (
                    "FICTIONAL synthetic training policy for the FinTrust capstone. "
                    "Not a real bank policy and not operational guidance."
                ),
                "document_type": policy_data["document_type"],
                "is_active": True,
                "document_metadata": {
                    "document_name": policy_data["document_name"],
                    "version": policy_data["version"],
                    "fictional": True,
                    "training_only": True,
                    "not_a_real_bank_policy": True,
                    "owner": "Synthetic capstone training dataset",
                },
            }
            if policy is None:
                policy = Policy(
                    document_name=policy_data["document_name"],
                    version=policy_data["version"],
                    **policy_values,
                )
                session.add(policy)
                session.flush()
                created_policy = 1
            else:
                for key, value in policy_values.items():
                    setattr(policy, key, value)
                created_policy = 0

            created_chunks = 0
            updated_chunks = 0
            for chunk_index, (section, content) in enumerate(policy_data["sections"]):
                chunk_metadata = {
                    "document_name": policy.document_name,
                    "version": policy.version,
                    "section": section,
                    "chunk_index": chunk_index,
                    "fictional": True,
                    "training_only": True,
                    "not_a_real_bank_policy": True,
                }
                chunk = session.scalar(
                    select(PolicyChunk).where(
                        PolicyChunk.policy_id == policy.id,
                        PolicyChunk.chunk_index == chunk_index,
                    )
                )
                if chunk is None:
                    chunk = PolicyChunk(
                        policy_id=policy.id,
                        chunk_index=chunk_index,
                        section=section,
                        content=content,
                        embedding=None,
                        chunk_metadata=chunk_metadata,
                        token_count=len(content.split()),
                    )
                    session.add(chunk)
                    created_chunks += 1
                else:
                    content_changed = chunk.content != content or chunk.section != section
                    merged_metadata = dict(chunk.chunk_metadata or {})
                    merged_metadata.update(chunk_metadata)
                    chunk.section = section
                    chunk.content = content
                    chunk.chunk_metadata = merged_metadata
                    chunk.token_count = len(content.split())
                    if content_changed:
                        chunk.embedding = None
                    updated_chunks += 1
            session.flush()
            return {
                "policy_id": policy.id,
                "created_policy": created_policy,
                "created_chunks": created_chunks,
                "updated_chunks": updated_chunks,
                "section_count": len(policy_data["sections"]),
            }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ingest the clearly fictional sample banking policy and generate embeddings"
    )
    parser.add_argument("--policy-file", type=Path, default=DEFAULT_POLICY_FILE)
    parser.add_argument("--force", action="store_true", help="Regenerate existing embeddings")
    parser.add_argument(
        "--embed-all-policies",
        action="store_true",
        help="Embed every stored policy chunk instead of only the ingested document/version",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mock", action="store_true", help="Use deterministic mock embeddings")
    mode.add_argument("--live", action="store_true", help="Use the live Gemini embedding API")
    args = parser.parse_args()

    settings = get_settings()
    if args.mock:
        settings = settings.model_copy(update={"gemini_mock_mode": True})
    elif args.live:
        settings = settings.model_copy(update={"gemini_mock_mode": False})

    try:
        initialize_database()
        policy_data = load_policy_file(args.policy_file)
        ingestion = upsert_policy_and_chunks(policy_data)
        embedding_service = EmbeddingService(settings)
        with SessionLocal() as session:
            with session.begin():
                embedding_result = embedding_service.embed_policy_chunks(
                    session,
                    document_name=(
                        None if args.embed_all_policies else policy_data["document_name"]
                    ),
                    version=None if args.embed_all_policies else policy_data["version"],
                    force=args.force,
                )
        print(
            json.dumps(
                {
                    "document_name": policy_data["document_name"],
                    "version": policy_data["version"],
                    "mock_mode": settings.gemini_mock_mode,
                    "embedding_model": settings.gemini_embedding_model,
                    "ingestion": ingestion,
                    "embeddings": embedding_result,
                    "fictional_training_policy": True,
                },
                indent=2,
            )
        )
        return 0
    except (OSError, SQLAlchemyError, ValueError, RuntimeError) as exc:
        print(
            json.dumps(
                {"ingested": False, "error_type": type(exc).__name__, "error": str(exc)},
                indent=2,
            ),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
