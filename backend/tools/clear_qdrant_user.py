"""Clear local/UAT Qdrant vectors for one user or one document.

Usage:
  python tools/clear_qdrant_user.py --user-id USER_ID
  python tools/clear_qdrant_user.py --user-id USER_ID --document-id DOCUMENT_ID
"""

import argparse
import asyncio

from app.core.qdrant import delete_user_collection, delete_vectors_for_document


async def _main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-id", required=True)
    parser.add_argument("--document-id")
    args = parser.parse_args()

    if args.document_id:
        deleted = await delete_vectors_for_document(args.user_id, args.document_id)
        print(f"deleted_vectors={deleted}")
        return

    await delete_user_collection(args.user_id)
    print("deleted_collection=true")


if __name__ == "__main__":
    asyncio.run(_main())
