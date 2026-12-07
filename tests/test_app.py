from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import backend.config as cfg
import backend.db as db_mod
from backend.main import app
from backend.parser import normalize_test_payload, parse_bulk_text_to_test


class _FakeMongoCursor:
    def __init__(self, docs: list[dict]):
        self._docs = docs

    def sort(self, field: str, direction: int):
        reverse = direction < 0
        self._docs.sort(key=lambda d: str(d.get(field) or ""), reverse=reverse)
        return self

    def limit(self, n: int):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class _FakeMongoCollection:
    def __init__(self):
        self._docs: list[dict] = []

    def _matches(self, doc: dict, query: dict) -> bool:
        for k, v in query.items():
            if isinstance(v, dict):
                if "$in" in v and doc.get(k) not in v["$in"]:
                    return False
                if "$lt" in v and not (str(doc.get(k) or "") < str(v["$lt"])):
                    return False
            elif doc.get(k) != v:
                return False
        return True

    def create_index(self, *args, **kwargs):
        return "idx"

    def find_one(self, query: dict):
        for d in self._docs:
            if self._matches(d, query):
                return dict(d)
        return None

    def find(self, query: dict, projection=None):
        matched = [dict(d) for d in self._docs if self._matches(d, query)]
        return _FakeMongoCursor(matched)

    def count_documents(self, query: dict, limit: int = 0) -> int:
        cnt = sum(1 for d in self._docs if self._matches(d, query))
        return min(cnt, limit) if limit else cnt

    def estimated_document_count(self) -> int:
        return len(self._docs)

    def insert_one(self, doc: dict):
        self._docs.append(dict(doc))

    def update_one(self, query: dict, update: dict, upsert: bool = False):
        class _Res:
            def __init__(self, matched: int):
                self.matched_count = matched

        for d in self._docs:
            if self._matches(d, query):
                if "$set" in update:
                    d.update(update["$set"])
                return _Res(1)
        if upsert:
            new_doc = dict(query)
            if "$setOnInsert" in update:
                new_doc.update(update["$setOnInsert"])
            if "$set" in update:
                new_doc.update(update["$set"])
            self._docs.append(new_doc)
            return _Res(0)
        return _Res(0)

    def delete_one(self, query: dict):
        for i, d in enumerate(self._docs):
            if self._matches(d, query):
                self._docs.pop(i)
                return

    def delete_many(self, query: dict):
        before = len(self._docs)
        self._docs = [d for d in self._docs if not self._matches(d, query)]
        removed = before - len(self._docs)

        class _DelRes:
            def __init__(self, count: int):
                self.deleted_count = count

        return _DelRes(removed)


class _FakeMongoDB:
    def __init__(self):
        self.users = _FakeMongoCollection()
        self.attempts = _FakeMongoCollection()
        self.bookmarks = _FakeMongoCollection()
        self.updates = _FakeMongoCollection()
        self.study_materials = _FakeMongoCollection()

    def command(self, name: str):
        return {"ok": 1}


@pytest.fixture()
def test_client(tmp_path: Path, monkeypatch):
    from backend.security import LIMITER

    LIMITER._hits.clear()
    db_file = tmp_path / "test_suite.db"
    monkeypatch.setattr(cfg, "DATABASE_PATH", db_file)
    monkeypatch.setattr(cfg, "TURSO_DATABASE_URL", "")
    monkeypatch.setattr(cfg, "TURSO_AUTH_TOKEN", "")
    monkeypatch.setattr(cfg, "MONGODB_URI", "")
    monkeypatch.setattr(cfg, "FIREBASE_WEB_CONFIG", {})
    monkeypatch.setattr(cfg, "FIREBASE_PROJECT_ID", "")
    monkeypatch.setattr(cfg, "FIREBASE_SERVICE_ACCOUNT_JSON", "")
    monkeypatch.setattr(cfg, "FIREBASE_CREDENTIALS_PATH", "")
    monkeypatch.setattr(cfg, "USER_DB_BACKEND", "auto")
    db_mod._INITIALIZED_TARGETS.clear()
    db_mod.init_db(db_file)

    with TestClient(app) as client:
        yield client


def test_parser_supports_multiple_json_and_text_formats():
    qb = {
        "quiz_name": "History Quiz",
        "timer": 60,
        "negative_marks": 0.25,
        "questions": [
            {
                "question": "Capital of Maurya Empire?",
                "options": ["Taxila", "Pataliputra", "Ujjain", "Kalinga"],
                "correct_option_id": 1,
                "explanation": "Pataliputra was the capital.",
            }
        ],
    }
    norm_qb = normalize_test_payload(qb)
    assert norm_qb["title"] == "History Quiz"
    assert norm_qb["questions"][0]["correct_index"] == 1
    assert norm_qb["duration_minutes"] == 1

    arr = [
        {
            "q": {"en": "2 + 2 = ?", "hi": "2 + 2 = ?"},
            "options": [
                {"text": "3", "isCorrect": False},
                {"text": "4", "isCorrect": True},
            ],
        }
    ]
    norm_arr = normalize_test_payload(arr, fallback_title="Math Test")
    assert norm_arr["title"] == "Math Test"
    assert norm_arr["questions"][0]["correct_index"] == 1

    bulk = """
    Q1) Largest planet in our solar system?
    HI) सौरमंडल का सबसे बड़ा ग्रह कौन सा है?
    A) Earth
    B) Mars
    C) Jupiter ✅
    D) Saturn
    Sol: Jupiter is the largest planet.
    """
    parsed = parse_bulk_text_to_test(bulk, title="Space Quiz")
    assert len(parsed["questions"]) == 1
    assert parsed["questions"][0]["correct_index"] == 2
    assert "Jupiter" in parsed["questions"][0]["explanation"]


def test_admin_rbac_student_exam_leaderboard_and_backup_flow(test_client: TestClient):
    admin_reg = test_client.post(
        "/api/auth/register",
        json={"username": "platform_admin", "display_name": "Platform Admin", "password": "secret123"},
    )
    assert admin_reg.status_code == 200
    assert admin_reg.json()["user"]["role"] == "admin"
    admin_headers = {"Authorization": f"Bearer {admin_reg.json()['token']}"}

    stu_reg = test_client.post(
        "/api/auth/register",
        json={"username": "rohit_student", "display_name": "Rohit Kumar", "password": "pass1234"},
    )
    assert stu_reg.status_code == 200
    assert stu_reg.json()["user"]["role"] == "member"
    student_headers = {"Authorization": f"Bearer {stu_reg.json()['token']}"}

    assert test_client.post("/api/exams", json={"name": "Blocked"}, headers=student_headers).status_code == 403
    assert test_client.get("/api/admin/status", headers=student_headers).status_code == 403

    ex_res = test_client.post(
        "/api/exams",
        json={"name": "RRB NTPC", "description": "Railway mock tests"},
        headers=admin_headers,
    )
    assert ex_res.status_code == 200
    exam_id = ex_res.json()["exam"]["id"]

    sample_payload = {
        "title": "NTPC Math Mini Mock",
        "duration_minutes": 10,
        "positive_marks": 2,
        "negative_marks": 0.5,
        "questions": [
            {
                "id": "q1",
                "section": "Math",
                "question": "What is 15 * 4?",
                "options": ["50", "60", "65", "70"],
                "correct_index": 1,
                "explanation": "15 times 4 equals 60.",
            },
            {
                "id": "q2",
                "section": "Math",
                "question": "Square root of 144?",
                "options": ["11", "12", "13", "14"],
                "correct_index": 1,
                "explanation": "12 * 12 = 144.",
            },
        ],
    }
    up = test_client.post(
        "/api/tests/upload",
        data={"exam_id": exam_id, "difficulty": "PYQ", "raw_content": json.dumps(sample_payload)},
        headers=admin_headers,
    )
    assert up.status_code == 200
    test_id = up.json()["test"]["id"]

    assert test_client.get(f"/api/tests/{test_id}/export-json", headers=student_headers).status_code == 403
    assert test_client.get(f"/api/tests/{test_id}/export-json", headers=admin_headers).status_code == 200

    start = test_client.post(
        "/api/attempts/start",
        json={"test_id": test_id, "mode": "exam"},
        headers=student_headers,
    )
    assert start.status_code == 200
    attempt_id = start.json()["attempt_id"]
    sent_questions = start.json()["test"]["questions"]
    assert "correct_index" not in sent_questions[0]
    assert "explanation" not in sent_questions[0]

    sub = test_client.post(
        f"/api/attempts/{attempt_id}/submit",
        json={
            "answers": {"q1": 1, "q2": 0},
            "marked": ["q2"],
            "timings": {"q1": 12, "q2": 18},
            "time_taken_seconds": 30,
        },
        headers=student_headers,
    )
    assert sub.status_code == 200
    res_data = sub.json()
    assert res_data["score"] == 1.5
    assert res_data["accuracy"] == 50.0

    vault = test_client.get("/api/bookmarks?mistakes_only=true", headers=student_headers)
    assert vault.status_code == 200
    assert any(b["question_id"] == "q2" for b in vault.json()["bookmarks"])

    lb = test_client.get(f"/api/leaderboard?test_id={test_id}", headers=student_headers)
    assert lb.status_code == 200
    assert lb.json()["entries"][0]["display_name"] == "Rohit Kumar"

    backup_resp = test_client.get("/api/admin/backup", headers=admin_headers)
    assert backup_resp.status_code == 200
    assert backup_resp.json()["schema"] == "testapplication_backup_v2"


def test_multidb_mongodb_users_with_sql_tests_end_to_end(tmp_path: Path, monkeypatch):
    import backend.mongo_db as mongo_mod
    import backend.store as store_mod

    db_file = tmp_path / "tests_only.db"
    fake_mongo = _FakeMongoDB()

    monkeypatch.setattr(cfg, "DATABASE_PATH", db_file)
    monkeypatch.setattr(cfg, "TURSO_DATABASE_URL", "")
    monkeypatch.setattr(cfg, "TURSO_AUTH_TOKEN", "")
    monkeypatch.setattr(cfg, "MONGODB_URI", "mongodb+srv://demo:pass@cluster.mongodb.net/")
    monkeypatch.setattr(mongo_mod, "get_mongo_db", lambda: fake_mongo)
    monkeypatch.setattr(store_mod, "get_mongo_db", lambda: fake_mongo)

    db_mod._INITIALIZED_TARGETS.clear()
    db_mod.init_db(db_file)

    with TestClient(app) as client:
        # Health reports split stores
        h = client.get("/api/health").json()
        assert h["user_db"] == "mongodb"
        assert h["test_db"] == "sqlite"

        # Register admin & student into MongoDB
        adm = client.post(
            "/api/auth/register",
            json={"username": "mongo_admin", "display_name": "Mongo Admin", "password": "pw1234"},
        )
        assert adm.status_code == 200
        adm_h = {"Authorization": f"Bearer {adm.json()['token']}"}

        stu = client.post(
            "/api/auth/register",
            json={"username": "asha_student", "display_name": "Asha Singh", "password": "pw1234"},
        )
        assert stu.status_code == 200
        stu_h = {"Authorization": f"Bearer {stu.json()['token']}"}

        # Verify users live in MongoDB (not SQLite)
        assert fake_mongo.users.count_documents({"username": "asha_student"}) == 1

        # Upload test to SQLite/Turso store
        ex = client.post("/api/exams", json={"name": "UPSC GS"}, headers=adm_h).json()["exam"]
        up = client.post(
            "/api/tests/upload",
            data={
                "exam_id": ex["id"],
                "raw_content": json.dumps(
                    {
                        "title": "Polity MultiDB Test",
                        "questions": [
                            {
                                "id": "p1",
                                "question": "Article 32 relates to?",
                                "options": ["Writs", "Tax", "Trade", "Defense"],
                                "correct_index": 0,
                                "explanation": "Constitutional remedies.",
                            }
                        ],
                    }
                ),
            },
            headers=adm_h,
        )
        assert up.status_code == 200
        tid = up.json()["test"]["id"]

        # Student takes Practice Mode, answers right, submits
        st = client.post("/api/attempts/start", json={"test_id": tid, "mode": "practice"}, headers=stu_h).json()
        ans = client.post(
            f"/api/attempts/{st['attempt_id']}/answer",
            json={"question_id": "p1", "selected_index": 0},
            headers=stu_h,
        ).json()
        assert ans["feedback"]["is_correct"] is True

        sub = client.post(
            f"/api/attempts/{st['attempt_id']}/submit",
            json={"answers": {"p1": 0}, "marked": [], "timings": {"p1": 5}, "time_taken_seconds": 5},
            headers=stu_h,
        ).json()
        assert sub["score"] == 2.0

        # Leaderboard & History pull cleanly across MongoDB + SQL
        lb = client.get(f"/api/leaderboard?exam_id={ex['id']}", headers=stu_h).json()
        assert lb["entries"][0]["display_name"] == "Asha Singh"

        hist = client.get("/api/attempts/my/history", headers=stu_h).json()
        assert hist["attempts"][0]["test_title"] == "Polity MultiDB Test"

        # Unified backup includes both stores
        bkp = client.get("/api/admin/backup", headers=adm_h).json()
        assert any(u["username"] == "asha_student" for u in bkp["users"])
        assert any(t["id"] == tid for t in bkp["tests"])


def test_turso_hrana_v2_pipeline_encoding_and_row_mapping(monkeypatch):
    captured_requests: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/pipeline"
        assert request.headers["Authorization"] == "Bearer test_turso_token"
        body = json.loads(request.content.decode("utf-8"))
        captured_requests.append(body)
        return httpx.Response(
            200,
            json={
                "baton": "baton_123",
                "base_url": None,
                "results": [
                    {
                        "type": "ok",
                        "response": {
                            "type": "execute",
                            "result": {
                                "cols": [
                                    {"name": "id", "decltype": "TEXT"},
                                    {"name": "score", "decltype": "REAL"},
                                    {"name": "count", "decltype": "INTEGER"},
                                ],
                                "rows": [
                                    [
                                        {"type": "text", "value": "u1"},
                                        {"type": "float", "value": 18.5},
                                        {"type": "integer", "value": "42"},
                                    ]
                                ],
                                "affected_row_count": 1,
                                "last_insert_rowid": None,
                            },
                        },
                    }
                ],
            },
        )

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(db_mod, "_SHARED_HTTP_CLIENT", mock_client)

    conn = db_mod.TursoConnection("libsql://demo-user.turso.io", "test_turso_token")
    assert conn.base_http_url == "https://demo-user.turso.io"
    assert db_mod._normalize_turso_http_url("turso://demo-user.turso.io") == "https://demo-user.turso.io"
    assert db_mod._normalize_turso_http_url("turso//demo-user.turso.io") == "https://demo-user.turso.io"

    cur = conn.execute(
        "SELECT id, score, count FROM attempts WHERE score >= ? AND count = ? AND note IS ?",
        (2.5, 10, None),
    )
    row = cur.fetchone()
    assert row is not None
    assert row["id"] == "u1"
    assert row[0] == "u1"
    assert row["score"] == 18.5
    assert row["count"] == 42
    assert dict(row) == {"id": "u1", "score": 18.5, "count": 42}

    sent_args = captured_requests[0]["requests"][0]["stmt"]["args"]
    assert sent_args == [
        {"type": "float", "value": 2.5},
        {"type": "integer", "value": "10"},
        {"type": "null"},
    ]


def test_firebase_google_login_and_firestore_user_store(tmp_path: Path, monkeypatch):
    import backend.firebase_db as fb_mod
    import backend.routes.auth_routes as auth_routes_mod
    import backend.store as store_mod

    class _FakeSnap:
        def __init__(self, doc_id: str, data: dict | None, ref):
            self.id = doc_id
            self._data = dict(data) if data is not None else None
            self.exists = data is not None
            self.reference = ref

        def to_dict(self):
            return dict(self._data) if self._data is not None else {}

    class _FakeDocRef:
        def __init__(self, store: dict[str, dict], doc_id: str):
            self._store = store
            self._id = doc_id

        def set(self, data: dict, merge: bool = False):
            if merge and self._id in self._store:
                self._store[self._id].update(dict(data))
            else:
                self._store[self._id] = dict(data)

        def get(self):
            return _FakeSnap(self._id, self._store.get(self._id), self)

        def delete(self):
            self._store.pop(self._id, None)

    class _FakeQuery:
        def __init__(self, store: dict[str, dict], filters: list[tuple[str, str, object]] | None = None, lim: int = 0):
            self._store = store
            self._filters = filters or []
            self._limit = lim

        def where(self, field: str, op: str, value: object):
            return _FakeQuery(self._store, [*self._filters, (field, op, value)], self._limit)

        def limit(self, n: int):
            return _FakeQuery(self._store, self._filters, n)

        def stream(self):
            out = []
            for doc_id, data in self._store.items():
                ok = True
                for field, op, val in self._filters:
                    if op == "==" and data.get(field) != val:
                        ok = False
                        break
                if ok:
                    out.append(_FakeSnap(doc_id, data, _FakeDocRef(self._store, doc_id)))
            if self._limit:
                out = out[: self._limit]
            return out

    class _FakeCollection(_FakeQuery):
        def __init__(self, store: dict[str, dict]):
            super().__init__(store)

        def document(self, doc_id: str):
            return _FakeDocRef(self._store, doc_id)

    class _FakeFirestoreClient:
        def __init__(self):
            self.project = "demo-firebase-proj"
            self._cols: dict[str, dict[str, dict]] = {"users": {}, "attempts": {}, "bookmarks": {}, "leaderboards": {}}

        def collection(self, name: str):
            return _FakeCollection(self._cols.setdefault(name, {}))

    fake_fs = _FakeFirestoreClient()
    db_file = tmp_path / "fs_tests.db"
    monkeypatch.setattr(cfg, "DATABASE_PATH", db_file)
    monkeypatch.setattr(cfg, "TURSO_DATABASE_URL", "")
    monkeypatch.setattr(cfg, "TURSO_AUTH_TOKEN", "")
    monkeypatch.setattr(cfg, "MONGODB_URI", "")
    monkeypatch.setattr(cfg, "USER_DB_BACKEND", "firestore")
    monkeypatch.setattr(cfg, "FIREBASE_PROJECT_ID", "demo-firebase-proj")
    monkeypatch.setattr(
        cfg,
        "FIREBASE_WEB_CONFIG",
        {"apiKey": "AIzaDemoKey", "authDomain": "demo.firebaseapp.com", "projectId": "demo-firebase-proj"},
    )
    monkeypatch.setattr(fb_mod, "is_firestore_configured", lambda: True)
    monkeypatch.setattr(store_mod, "is_firestore_configured", lambda: True)
    monkeypatch.setattr(fb_mod, "get_firestore_client", lambda: fake_fs)
    monkeypatch.setattr(store_mod, "get_firestore_client", lambda: fake_fs)

    def fake_verify(token: str):
        if token == "fake_google_admin_id_token_12345":
            return {"uid": "fb_uid_1", "email": "founder@example.com", "name": "Founder Admin"}
        return {"uid": "fb_uid_2", "email": "student@example.com", "name": "Ravi Student"}

    monkeypatch.setattr(auth_routes_mod, "verify_firebase_id_token", fake_verify)
    db_mod._INITIALIZED_TARGETS.clear()
    db_mod.init_db(db_file)

    with TestClient(app) as client:
        fb_cfg = client.get("/api/auth/firebase-config").json()
        assert fb_cfg["enabled"] is True
        assert fb_cfg["config"]["projectId"] == "demo-firebase-proj"

        # 1st Firebase Google sign-in becomes Admin in Firestore
        adm_res = client.post("/api/auth/firebase", json={"id_token": "fake_google_admin_id_token_12345"})
        assert adm_res.status_code == 200
        assert adm_res.json()["user"]["role"] == "admin"
        adm_h = {"Authorization": f"Bearer {adm_res.json()['token']}"}

        # 2nd Firebase Google sign-in becomes Student in Firestore
        stu_res = client.post("/api/auth/firebase", json={"id_token": "fake_google_student_id_token_12345"})
        assert stu_res.status_code == 200
        assert stu_res.json()["user"]["role"] == "member"
        stu_h = {"Authorization": f"Bearer {stu_res.json()['token']}"}

        # Admin status reflects Firestore user DB
        st_resp = client.get("/api/admin/status", headers=adm_h).json()
        assert st_resp["user_db"]["engine"] == "firestore"
        assert st_resp["firebase"]["connected"] is True

        # Admin uploads test -> Student takes it -> Leaderboard reads from Firestore
        ex = client.post("/api/exams", json={"name": "CDS Mock"}, headers=adm_h).json()["exam"]
        up = client.post(
            "/api/tests/upload",
            data={
                "exam_id": ex["id"],
                "raw_content": json.dumps(
                    {
                        "title": "CDS Polity Set",
                        "questions": [
                            {
                                "id": "c1",
                                "question": "Smallest state of India by area?",
                                "options": ["Sikkim", "Goa", "Tripura", "Nagaland"],
                                "correct_index": 1,
                            }
                        ],
                    }
                ),
            },
            headers=adm_h,
        ).json()["test"]

        att = client.post("/api/attempts/start", json={"test_id": up["id"], "mode": "exam"}, headers=stu_h).json()
        sub = client.post(
            f"/api/attempts/{att['attempt_id']}/submit",
            json={"answers": {"c1": 1}, "marked": [], "timings": {"c1": 4}, "time_taken_seconds": 4},
            headers=stu_h,
        ).json()
        assert sub["score"] == 2.0
        lb = client.get(f"/api/leaderboard?test_id={up['id']}", headers=stu_h).json()
        assert lb["entries"][0]["display_name"] == "Ravi Student"


def test_spa_and_health_routes(test_client: TestClient):
    health = test_client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    boot = test_client.get("/api/bootstrap")
    assert boot.status_code == 200
    bdata = boot.json()
    assert "counts" in bdata and "exams" in bdata and "tests" in bdata

    home = test_client.get("/")
    assert home.status_code == 200
    assert "TestApp" in home.text


def test_onboarding_deduped_history_accuracy_admin_moderation_and_7day_cleanup(
    tmp_path: Path, monkeypatch
):
    import backend.firebase_db as fb_mod
    import backend.routes.auth_routes as auth_routes_mod

    db_file = tmp_path / "feature_suite.db"
    monkeypatch.setattr(cfg, "DATABASE_PATH", db_file)
    monkeypatch.setattr(cfg, "TURSO_DATABASE_URL", "")
    monkeypatch.setattr(cfg, "TURSO_AUTH_TOKEN", "")
    monkeypatch.setattr(cfg, "MONGODB_URI", "")
    monkeypatch.setattr(cfg, "USER_DB_BACKEND", "sql")
    monkeypatch.setattr(cfg, "FIREBASE_PROJECT_ID", "demo-proj")
    monkeypatch.setattr(cfg, "FIREBASE_WEB_CONFIG", {"apiKey": "k", "projectId": "demo-proj"})
    monkeypatch.setattr(fb_mod, "is_firestore_configured", lambda: False)
    monkeypatch.setattr(
        auth_routes_mod,
        "verify_firebase_id_token",
        lambda token: {"uid": "fb_new_u1", "email": "newuser@example.com", "name": "Google Default"},
    )
    db_mod._INITIALIZED_TARGETS.clear()
    db_mod.init_db(db_file)

    with TestClient(app) as client:
        # 1. Create admin + exam + test
        adm = client.post(
            "/api/auth/register",
            json={"username": "owner_admin", "display_name": "Owner Admin", "password": "pw1234"},
        ).json()
        adm_h = {"Authorization": f"Bearer {adm['token']}"}

        exam = client.post("/api/exams", json={"name": "SSC GD"}, headers=adm_h).json()["exam"]
        test_obj = client.post(
            "/api/tests/upload",
            data={
                "exam_id": exam["id"],
                "raw_content": json.dumps(
                    {
                        "title": "SSC GD Mini Set",
                        "questions": [
                            {"id": "g1", "question": "1+1?", "options": ["1", "2"], "correct_index": 1},
                            {"id": "g2", "question": "2+2?", "options": ["3", "4"], "correct_index": 1},
                        ],
                    }
                ),
            },
            headers=adm_h,
        ).json()["test"]

        # 2. First-time Firebase signup returns is_new_user=True & needs_onboarding=True
        fb_res = client.post("/api/auth/firebase", json={"id_token": "valid_demo_token_1234567890"})
        assert fb_res.status_code == 200
        fb_json = fb_res.json()
        assert fb_json["is_new_user"] is True
        assert fb_json["user"]["needs_onboarding"] is True
        stu_id = fb_json["user"]["id"]
        stu_h = {"Authorization": f"Bearer {fb_json['token']}"}

        # Complete onboarding: custom name, custom username, password, target exam
        prof = client.patch(
            "/api/auth/profile",
            json={
                "display_name": "Custom Aspirant",
                "username": "custom_user1",
                "password": "mypassword1",
                "target_exam_id": exam["id"],
                "complete_onboarding": True,
            },
            headers=stu_h,
        )
        assert prof.status_code == 200
        assert prof.json()["user"]["display_name"] == "Custom Aspirant"
        assert prof.json()["user"]["target_exam_name"] == "SSC GD"
        assert prof.json()["user"]["needs_onboarding"] is False

        # Can now login with username + newly set optional password
        pw_login = client.post(
            "/api/auth/login", json={"username": "custom_user1", "password": "mypassword1"}
        )
        assert pw_login.status_code == 200
        stu_h = {"Authorization": f"Bearer {pw_login.json()['token']}"}

        # 3. Repeat same test twice: attempt 1 -> 50% acc, attempt 2 -> 100% acc
        att1 = client.post("/api/attempts/start", json={"test_id": test_obj["id"]}, headers=stu_h).json()
        client.post(
            f"/api/attempts/{att1['attempt_id']}/submit",
            json={"answers": {"g1": 1, "g2": 0}, "marked": [], "timings": {}, "time_taken_seconds": 10},
            headers=stu_h,
        )
        att2 = client.post("/api/attempts/start", json={"test_id": test_obj["id"]}, headers=stu_h).json()
        client.post(
            f"/api/attempts/{att2['attempt_id']}/submit",
            json={"answers": {"g1": 1, "g2": 1}, "marked": [], "timings": {}, "time_taken_seconds": 8},
            headers=stu_h,
        )

        # History shows ONLY 1 deduplicated item with attempt_number == 2 and latest score
        hist = client.get("/api/attempts/my/history", headers=stu_h).json()["attempts"]
        assert len(hist) == 1
        assert hist[0]["id"] == att2["attempt_id"]
        assert hist[0]["attempt_number"] == 2
        assert hist[0]["accuracy"] == 100.0

        # Overall summary counts 1 unique test and 100.0% accuracy (not average of duplicate repeats)
        me = client.get("/api/auth/me", headers=stu_h).json()
        assert me["stats"]["completed_tests"] == 1
        assert me["stats"]["total_attempts"] == 2
        assert me["stats"]["avg_accuracy"] == 100.0

        # 4. 7-day auto-wrong cleanup preserves manual bookmarks and deletes >7d mistakes
        old_iso = db_mod.utc_days_ago(9)
        with db_mod.db_session(db_file) as conn:
            conn.execute(
                "INSERT INTO bookmarks (id, user_id, test_id, question_id, note, is_mistake, created_at) VALUES (?, ?, ?, ?, '', 0, ?)",
                ("bm_manual_old", stu_id, test_obj["id"], "g1", old_iso),
            )
            conn.execute(
                "UPDATE bookmarks SET created_at = ? WHERE user_id = ? AND is_mistake = 1",
                (old_iso, stu_id),
            )

        clean_res = client.post("/api/admin/cleanup-mistakes", headers=adm_h)
        assert clean_res.status_code == 200
        assert clean_res.json()["removed"] >= 1

        remaining_bm = client.get("/api/bookmarks", headers=stu_h).json()["bookmarks"]
        assert len(remaining_bm) == 1
        assert remaining_bm[0]["question_id"] == "g1"
        assert remaining_bm[0]["is_mistake"] is False

        # 5. Admin studio user detail, warn, ban & unban enforcement
        detail = client.get(f"/api/admin/users/{stu_id}", headers=adm_h)
        assert detail.status_code == 200
        assert detail.json()["user"]["target_exam_name"] == "SSC GD"
        assert detail.json()["stats"]["avg_accuracy"] == 100.0

        warned = client.post(
            f"/api/admin/users/{stu_id}/warn", json={"reason": "Avoid spam"}, headers=adm_h
        )
        assert warned.status_code == 200
        assert warned.json()["user"]["warnings_count"] == 1
        assert warned.json()["user"]["last_warning_reason"] == "Avoid spam"

        banned = client.patch(
            f"/api/admin/users/{stu_id}/ban", json={"banned": True, "reason": "Cheating"}, headers=adm_h
        )
        assert banned.status_code == 200
        assert banned.json()["user"]["is_banned"] is True

        # Banned user cannot login or start attempts
        blocked_login = client.post(
            "/api/auth/login", json={"username": "custom_user1", "password": "mypassword1"}
        )
        assert blocked_login.status_code == 403
        blocked_start = client.post(
            "/api/attempts/start", json={"test_id": test_obj["id"]}, headers=stu_h
        )
        assert blocked_start.status_code == 403

        unbanned = client.patch(
            f"/api/admin/users/{stu_id}/ban", json={"banned": False, "reason": ""}, headers=adm_h
        )
        assert unbanned.status_code == 200
        assert unbanned.json()["user"]["is_banned"] is False


def test_security_hardening_defenses(test_client: TestClient):
    from backend.security import LIMITER

    LIMITER._hits.clear()

    # 1. Security headers + disabled public OpenAPI/Swagger
    home = test_client.get("/")
    assert home.status_code == 200
    assert home.headers.get("X-Content-Type-Options") == "nosniff"
    assert home.headers.get("X-Frame-Options") == "DENY"
    assert home.headers.get("Cross-Origin-Opener-Policy") == "same-origin-allow-popups"
    assert "frame-ancestors 'none'" in home.headers.get("Content-Security-Policy", "")
    assert test_client.get("/docs").status_code == 404
    assert test_client.get("/openapi.json").status_code == 404

    me_res = test_client.get("/api/auth/me")
    assert me_res.headers.get("Cache-Control") == "no-store"

    # Setup admin + two separate students
    adm = test_client.post(
        "/api/auth/register",
        json={"username": "sec_admin", "display_name": "Sec Admin", "password": "pw_sec_admin"},
    ).json()
    adm_h = {"Authorization": f"Bearer {adm['token']}"}

    victim = test_client.post(
        "/api/auth/register",
        json={"username": "victim_user", "display_name": "Victim", "password": "pw_victim_1"},
    ).json()
    victim_id = victim["user"]["id"]
    victim_h = {"Authorization": f"Bearer {victim['token']}"}

    other = test_client.post(
        "/api/auth/register",
        json={"username": "other_user", "display_name": "Other", "password": "pw_other_1"},
    ).json()
    other_h = {"Authorization": f"Bearer {other['token']}"}

    # 2. Cross-origin CSRF blocking on state-changing routes
    csrf_res = test_client.post(
        "/api/auth/login",
        json={"username": "sec_admin", "password": "pw_sec_admin"},
        headers={"Origin": "https://untrusted.example"},
    )
    assert csrf_res.status_code == 403

    # 3. Privilege escalation & tampered token rejection
    assert (
        test_client.patch(
            f"/api/admin/users/{other['user']['id']}/role",
            json={"role": "admin"},
            headers=other_h,
        ).status_code
        == 403
    )
    assert test_client.get("/api/admin/users", headers=other_h).status_code == 403
    assert test_client.get("/api/admin/backup", headers=other_h).status_code == 403
    assert (
        test_client.get("/api/admin/users", headers={"Authorization": "Bearer forged.sig"}).status_code
        == 401
    )

    # 4. Unsafe image URL sanitization + 5 MB upload size enforcement + safe filename header
    ex = test_client.post("/api/exams", json={"name": "Security Exam"}, headers=adm_h).json()["exam"]
    test_payload = {
        "title": "Security Upload Check",
        "questions": [
            {
                "id": "s1",
                "question": "Safe check?",
                "options": ["Yes", "No"],
                "correct_index": 0,
                "image": "javascript:alert(1)",
            },
            {
                "id": "s2",
                "question": "SVG block?",
                "options": ["Yes", "No"],
                "correct_index": 0,
                "image": "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=",
            },
            {
                "id": "s3",
                "question": "HTTPS ok?",
                "options": ["Yes", "No"],
                "correct_index": 0,
                "image": "https://cdn.example.com/diagram.png",
            },
        ],
    }
    up = test_client.post(
        "/api/tests/upload",
        data={"exam_id": ex["id"], "raw_content": json.dumps(test_payload)},
        headers=adm_h,
    )
    assert up.status_code == 200
    tid = up.json()["test"]["id"]

    detail_qs = test_client.get(f"/api/tests/{tid}", headers=victim_h).json()["test"]["questions"]
    assert detail_qs[0]["image"] is None
    assert detail_qs[1]["image"] is None
    assert detail_qs[2]["image"] == "https://cdn.example.com/diagram.png"

    oversized = "x" * (5 * 1024 * 1024 + 64)
    big_res = test_client.post(
        "/api/tests/upload",
        data={"exam_id": ex["id"], "raw_content": oversized},
        headers=adm_h,
    )
    assert big_res.status_code == 413

    # 5. Unauthenticated & cross-user IDOR blocking + double-submit lock
    att = test_client.post("/api/attempts/start", json={"test_id": tid}, headers=victim_h).json()
    att_id = att["attempt_id"]

    # Anonymous user cannot hijack, inspect, or submit victim's attempt
    with TestClient(app) as anon_client:
        assert (
            anon_client.post(
                f"/api/attempts/{att_id}/answer",
                json={"question_id": "s1", "selected_index": 1},
            ).status_code
            == 401
        )
        assert (
            anon_client.post(
                f"/api/attempts/{att_id}/submit",
                json={"answers": {"s1": 0}, "marked": [], "timings": {}, "time_taken_seconds": 1},
            ).status_code
            == 401
        )
        assert anon_client.get(f"/api/attempts/{att_id}").status_code == 401

    # Different authenticated user also blocked with 403
    assert (
        test_client.post(
            f"/api/attempts/{att_id}/answer",
            json={"question_id": "s1", "selected_index": 1},
            headers=other_h,
        ).status_code
        == 403
    )
    assert (
        test_client.post(
            f"/api/attempts/{att_id}/submit",
            json={"answers": {"s1": 0}, "marked": [], "timings": {}, "time_taken_seconds": 1},
            headers=other_h,
        ).status_code
        == 403
    )
    assert test_client.get(f"/api/attempts/{att_id}", headers=other_h).status_code == 403

    # Valid owner submit works once, second submit blocked with 400
    sub1 = test_client.post(
        f"/api/attempts/{att_id}/submit",
        json={"answers": {"s1": 0, "s2": 0, "s3": 0}, "marked": [], "timings": {}, "time_taken_seconds": 5},
        headers=victim_h,
    )
    assert sub1.status_code == 200
    sub2 = test_client.post(
        f"/api/attempts/{att_id}/submit",
        json={"answers": {"s1": 1}, "marked": [], "timings": {}, "time_taken_seconds": 99},
        headers=victim_h,
    )
    assert sub2.status_code == 400

    # 6. Token revocation upon password change (old token immediately invalid)
    old_victim_headers = dict(victim_h)
    pw_change = test_client.patch(
        "/api/auth/profile",
        json={"password": "new_strong_password_2"},
        headers=old_victim_headers,
    )
    assert pw_change.status_code == 200
    with TestClient(app) as fresh_client:
        assert fresh_client.get(f"/api/attempts/{att_id}", headers=old_victim_headers).status_code == 401
        new_victim_headers = {"Authorization": f"Bearer {pw_change.json()['token']}"}
        assert fresh_client.get(f"/api/attempts/{att_id}", headers=new_victim_headers).status_code == 200

    # 7. SQLi input strings & brute-force rate limiting (429)
    assert (
        test_client.post(
            "/api/auth/login",
            json={"username": "' OR '1'='1", "password": "' OR '1'='1"},
        ).status_code
        == 401
    )
    assert test_client.get("/api/tests?q='; DROP TABLE exams; --").status_code == 200
    assert test_client.get("/api/exams").json()["exams"][0]["id"] == ex["id"]

    for _ in range(10):
        test_client.post(
            "/api/auth/login",
            json={"username": "victim_user", "password": "wrong_password"},
        )
    rate_limited = test_client.post(
        "/api/auth/login",
        json={"username": "victim_user", "password": "new_strong_password_2"},
    )
    assert rate_limited.status_code == 429
    assert victim_id


def test_portal_updates_study_materials_and_auto_updater_whatsapp(tmp_path: Path, monkeypatch):
    import backend.auto_updater as auto_upd
    import backend.mongo_db as mongo_mod
    import backend.store as store_mod
    from backend.security import LIMITER

    LIMITER._hits.clear()
    fake_mongo = _FakeMongoDB()
    db_file = tmp_path / "portal_mongo.db"
    monkeypatch.setattr(cfg, "DATABASE_PATH", db_file)
    monkeypatch.setattr(cfg, "TURSO_DATABASE_URL", "")
    monkeypatch.setattr(cfg, "TURSO_AUTH_TOKEN", "")
    monkeypatch.setattr(cfg, "MONGODB_URI", "mongodb+srv://demo:pass@cluster.mongodb.net/")
    monkeypatch.setattr(cfg, "USER_DB_BACKEND", "mongodb")
    monkeypatch.setattr(mongo_mod, "get_mongo_db", lambda: fake_mongo)
    monkeypatch.setattr(store_mod, "get_mongo_db", lambda: fake_mongo)
    db_mod._INITIALIZED_TARGETS.clear()

    with TestClient(app) as client:
        # Bootstrap includes seeded portal sections and active_jobs count
        boot = client.get("/api/bootstrap").json()
        assert "portal" in boot
        assert boot["counts"]["active_jobs"] >= 3
        assert len(boot["portal"]["latest_jobs"]) >= 3
        assert len(boot["portal"]["admit_cards"]) >= 1
        assert len(boot["portal"]["results_and_keys"]) >= 1
        assert len(boot["portal"]["ticker"]) >= 1

        # Filters work cleanly on public routes
        central_jobs = client.get("/api/updates?category=latest_job&state_or_board=central").json()["updates"]
        assert any("SSC" in j["title"] for j in central_jobs)
        pyqs = client.get("/api/study-materials?type=PYQ").json()["materials"]
        assert len(pyqs) >= 1

        # Non-admin blocked from admin portal endpoints
        assert client.post("/api/admin/updates", json={"title": "Fake"}).status_code == 401

        # First registered user = admin
        admin_res = client.post(
            "/api/auth/register",
            json={"username": "portaladmin", "display_name": "Portal Admin", "password": "strong_password_1"},
        )
        assert admin_res.status_code == 200
        admin_h = {"Authorization": f"Bearer {admin_res.json()['token']}"}

        # Draft update stays hidden from public until published, and unsafe javascript: links are stripped
        draft_res = client.post(
            "/api/admin/updates",
            json={
                "title": "UPSC NDA 2027 Notification",
                "category": "latest_job",
                "state_or_board": "Central / UPSC",
                "qualification": ["12th Pass"],
                "total_posts": "400",
                "links": {
                    "apply_online": "javascript:alert(1)",
                    "notification_pdf": "https://upsc.gov.in/nda2027.pdf",
                },
                "linked_quiz_category": "SSC CGL",
                "status": "draft",
            },
            headers=admin_h,
        )
        assert draft_res.status_code == 200
        draft_obj = draft_res.json()["update"]
        assert draft_obj["links"]["apply_online"] == ""
        assert draft_obj["links"]["notification_pdf"] == "https://upsc.gov.in/nda2027.pdf"
        assert len(fake_mongo.updates._docs) >= 1

        with TestClient(app) as anon:
            assert anon.get(f"/api/updates/{draft_obj['slug']}").status_code == 404
            pub_titles = [u["title"] for u in anon.get("/api/updates").json()["updates"]]
            assert "UPSC NDA 2027 Notification" not in pub_titles
            assert anon.get("/api/leaderboard").status_code == 401

        # Publish draft -> immediately visible publicly
        pub_res = client.post(f"/api/admin/updates/{draft_obj['id']}/publish", headers=admin_h)
        assert pub_res.status_code == 200
        assert pub_res.json()["update"]["status"] == "published"
        assert client.get(f"/api/updates/{draft_obj['slug']}").status_code == 200

        # Add study material with unsafe URL rejection/cleaning + delete test
        mat_res = client.post(
            "/api/admin/study-materials",
            json={
                "title": "GK One-Liners 2026",
                "type": "Notes",
                "exam_category": "SSC CGL",
                "pdf_url": "https://ssc.gov.in/gk.pdf",
            },
            headers=admin_h,
        )
        assert mat_res.status_code == 200
        mat_id = mat_res.json()["material"]["id"]
        assert client.delete(f"/api/admin/study-materials/{mat_id}", headers=admin_h).status_code == 200

        # SSRF feed URL blocking
        for bad_feed in (
            "http://127.0.0.1:8000/secret",
            "http://169.254.169.254/latest/meta-data/",
            "http://localhost/feed.xml",
            "ftp://ssc.gov.in/file",
        ):
            bad_cfg = client.patch(
                "/api/admin/auto-fetch/config",
                json={"feeds": [bad_feed]},
                headers=admin_h,
            )
            assert bad_cfg.status_code == 400

        # Save auto-updater & CallMeBot WhatsApp config; verify secret masking
        saved_cfg = client.patch(
            "/api/admin/auto-fetch/config",
            json={
                "enabled": True,
                "interval_minutes": 60,
                "feeds": ["https://www.google.com/alerts/feeds/demo/ssc"],
                "gemini_api_key": "fake_gemini_secret_key",
                "whatsapp_provider": "callmebot",
                "whatsapp_phone": "+919876543210",
                "callmebot_apikey": "super_secret_cmb_key",
            },
            headers=admin_h,
        )
        assert saved_cfg.status_code == 200
        cfg_view = saved_cfg.json()["config"]
        assert cfg_view["gemini_configured"] is True
        assert cfg_view["whatsapp_configured"] is True
        assert cfg_view["whatsapp_phone_masked"] == "***3210"
        assert "fake_gemini_secret_key" not in json.dumps(cfg_view)
        assert "super_secret_cmb_key" not in json.dumps(cfg_view)

        # Mock external RSS + Gemini + WhatsApp CallMeBot + Meta Cloud API calls
        sample_atom = """<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>SSC Stenographer Grade C and D Admit Card 2026 Released</title>
            <link href="https://www.google.com/url?q=https://ssc.gov.in/steno-admit-2026.pdf"/>
            <content>SSC released hall tickets for Steno CBT examination.</content>
          </entry>
        </feed>"""

        seen_calls: list[tuple[str, str]] = []

        def mock_transport(request: httpx.Request) -> httpx.Response:
            seen_calls.append((request.method, str(request.url)))
            url_s = str(request.url)
            if "google.com/alerts/feeds" in url_s:
                return httpx.Response(200, text=sample_atom)
            if "generativelanguage.googleapis.com" in url_s:
                payload = {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "title": "SSC Stenographer Admit Card 2026",
                                                "category": "admit_card",
                                                "state_or_board": "Central / SSC",
                                                "qualification": ["12th Pass"],
                                                "short_info": "SSC Stenographer Grade C & D CBT Admit Cards released.",
                                                "last_date": "",
                                                "exam_date": "18 Dec 2026",
                                                "apply_start": "",
                                                "general_obc_fee": "₹100/-",
                                                "sc_st_female_fee": "₹0/-",
                                                "age_limit": "18-30 Years",
                                                "total_posts": "2,000+",
                                                "linked_quiz_category": "SSC CGL",
                                            }
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                }
                return httpx.Response(200, json=payload)
            if "api.callmebot.com" in url_s:
                assert "919876543210" in url_s
                assert "super_secret_cmb_key" in url_s
                return httpx.Response(200, text="Message queued")
            if "graph.facebook.com" in url_s:
                return httpx.Response(200, json={"messages": [{"id": "wamid.1"}]})
            return httpx.Response(404)

        with httpx.Client(transport=httpx.MockTransport(mock_transport)) as mocked_http:
            res1 = auto_upd.run_auto_fetch_cycle(manual=True, check_dns=False, http_client=mocked_http)
            assert res1["created_drafts"] == 1
            assert res1["draft_titles"] == ["SSC Stenographer Admit Card 2026"]
            assert "CallMeBot" in res1["whatsapp_status"]

            # Second run skips duplicate cleanly
            res2 = auto_upd.run_auto_fetch_cycle(manual=True, check_dns=False, http_client=mocked_http)
            assert res2["created_drafts"] == 0
            assert res2["skipped_duplicates"] >= 1

            # Meta WhatsApp Cloud API delivery check
            ok_meta, meta_msg = auto_upd.send_whatsapp_alert(
                {
                    "whatsapp_provider": "meta_cloud",
                    "whatsapp_phone": "+919876543210",
                    "whatsapp_cloud_token": "ea_token",
                    "whatsapp_phone_number_id": "1234567890",
                },
                "Test Meta Alert",
                http_client=mocked_http,
            )
            assert ok_meta is True
            assert "Meta Cloud" in meta_msg

        assert any("api.callmebot.com" in u for _, u in seen_calls)
        assert any("graph.facebook.com" in u for _, u in seen_calls)


def test_nested_exam_subfolders_and_recursive_filtering(test_client: TestClient):
    adm = test_client.post(
        "/api/auth/register",
        json={"username": "folderadmin", "display_name": "Folder Admin", "password": "strong_password_1"},
    )
    assert adm.status_code == 200
    adm_h = {"Authorization": f"Bearer {adm.json()['token']}"}

    # Level 0: SSC JE
    root_res = test_client.post(
        "/api/exams",
        json={"name": "SSC JE", "description": "Junior Engineer Exams"},
        headers=adm_h,
    )
    assert root_res.status_code == 200
    ssc_je = root_res.json()["exam"]
    assert ssc_je["depth"] == 0

    # Level 1: Civil Engineering & Electrical Engineering under SSC JE
    civil_res = test_client.post(
        "/api/exams",
        json={"name": "Civil Engineering", "parent_id": ssc_je["id"]},
        headers=adm_h,
    )
    elec_res = test_client.post(
        "/api/exams",
        json={"name": "Electrical Engineering", "parent_id": ssc_je["id"]},
        headers=adm_h,
    )
    assert civil_res.status_code == 200 and elec_res.status_code == 200
    civil = civil_res.json()["exam"]
    elec = elec_res.json()["exam"]
    assert civil["parent_id"] == ssc_je["id"]
    assert civil["depth"] == 1
    assert civil["full_path"] == "SSC JE › Civil Engineering"

    # Level 2: Same subfolder name "Full Mock Tests" under DIFFERENT Level-1 parents
    civil_mocks_res = test_client.post(
        "/api/exams",
        json={"name": "Full Mock Tests", "parent_id": civil["id"]},
        headers=adm_h,
    )
    assert civil_mocks_res.status_code == 200
    civil_mocks = civil_mocks_res.json()["exam"]
    assert civil_mocks["depth"] == 2
    assert civil_mocks["full_path"] == "SSC JE › Civil Engineering › Full Mock Tests"

    # Upload test creating a Level-2 subfolder via parent_exam_id under Electrical Engineering
    payload = {
        "title": "EE Full Mock 01",
        "questions": [
            {
                "question": "Ohm law formula?",
                "options": ["V=IR", "P=VI", "F=ma", "E=mc2"],
                "correct_index": 0,
            }
        ],
    }
    up_elec = test_client.post(
        "/api/tests/upload",
        data={
            "exam_name": "Full Mock Tests",
            "parent_exam_id": elec["id"],
            "raw_content": json.dumps(payload),
        },
        headers=adm_h,
    )
    assert up_elec.status_code == 200
    ee_test = up_elec.json()["test"]
    assert ee_test["exam_id"] != civil_mocks["id"]

    # Also upload a test inside Civil -> Full Mock Tests
    payload_civil = {
        "title": "Civil Full Mock 01",
        "questions": [
            {
                "question": "Standard consistency test uses which needle?",
                "options": ["Vicat Plunger", "Le Chatelier", "Marshall", "Los Angeles"],
                "correct_index": 0,
            }
        ],
    }
    up_civil = test_client.post(
        "/api/tests/upload",
        data={"exam_id": civil_mocks["id"], "raw_content": json.dumps(payload_civil)},
        headers=adm_h,
    )
    assert up_civil.status_code == 200

    # Verify rollups on parent folders
    exams_after = {e["id"]: e for e in test_client.get("/api/exams").json()["exams"]}
    assert exams_after[ssc_je["id"]]["subfolder_count"] == 2
    assert exams_after[ssc_je["id"]]["direct_test_count"] == 0
    assert exams_after[ssc_je["id"]]["test_count"] == 2
    assert exams_after[civil["id"]]["test_count"] == 1
    assert exams_after[elec["id"]]["test_count"] == 1

    # Recursive vs direct filtering on GET /api/tests
    sub_tests = test_client.get(f"/api/tests?exam_id={ssc_je['id']}&include_subfolders=true").json()["tests"]
    assert len(sub_tests) == 2
    direct_tests = test_client.get(f"/api/tests?exam_id={ssc_je['id']}&include_subfolders=false").json()["tests"]
    assert len(direct_tests) == 0

    # Circular parent move blocked (400)
    bad_move = test_client.patch(
        f"/api/exams/{ssc_je['id']}",
        json={"parent_id": civil_mocks["id"]},
        headers=adm_h,
    )
    assert bad_move.status_code == 400

    # Deleting parent folder deletes all nested subfolders & tests
    del_res = test_client.delete(f"/api/exams/{ssc_je['id']}", headers=adm_h)
    assert del_res.status_code == 200
    remaining_ids = {e["id"] for e in test_client.get("/api/exams").json()["exams"]}
    assert ssc_je["id"] not in remaining_ids
    assert civil["id"] not in remaining_ids
    assert civil_mocks["id"] not in remaining_ids
    assert ee_test["exam_id"] not in remaining_ids
    assert len(test_client.get(f"/api/tests?exam_id={ssc_je['id']}").json()["tests"]) == 0



