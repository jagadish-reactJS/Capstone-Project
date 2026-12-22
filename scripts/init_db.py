import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database.connection import check_database_health, initialize_database
from app.database.seed import seed_database


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize the FinTrust MySQL schema")
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Insert the deterministic fictional training dataset after schema creation",
    )
    args = parser.parse_args()

    health = check_database_health()
    if health["status"] != "healthy":
        print(json.dumps({"database": health, "initialized": False}, indent=2))
        return 1

    initialize_database()
    result: dict[str, object] = {
        "database": health,
        "schema_initialized": True,
        "seeded": False,
    }
    if args.seed:
        result["seed"] = seed_database()
        result["seeded"] = True

    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
