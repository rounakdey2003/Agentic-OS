import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core import mongo  # noqa: E402


def test_mirror_to_mongo_populates_legacy_id_field(monkeypatch):
    class Collection:
        def replace_one(self, filter_doc, document, upsert):
            self.filter_doc = filter_doc
            self.document = document
            self.upsert = upsert

    collection = Collection()

    class Database:
        def __getitem__(self, collection_name):
            assert collection_name == "audit_logs"
            return collection

    monkeypatch.setattr(mongo.settings, "is_mongodb_configured", lambda: True)
    monkeypatch.setattr(mongo, "get_mongo_db", lambda: Database())

    mongo.mirror_to_mongo("audit_logs", "audit-123", {"action": "test", "id": None})

    assert collection.filter_doc == {"_id": "audit-123"}
    assert collection.document["id"] == "audit-123"
    assert collection.document["_id"] == "audit-123"
    assert collection.document["action"] == "test"
    assert collection.upsert is True
