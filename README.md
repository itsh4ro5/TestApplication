# TestApp (`TestApplication`) — Free Open Exam & Leaderboard Platform

A public, multi-device exam preparation & leaderboard platform with a frosted **Glass UI**, supporting **Turso Cloud + MongoDB Atlas + Firebase Auth & Cloud Firestore**.

## Multi-Database Architecture
- **Exams & Test JSONs (`Turso Cloud` / Local SQLite):** Stores large bilingual question papers, sections, and explanations (5 GB free, no credit card).
- **Users, Attempts, Mistake Vault & Leaderboards (`MongoDB Atlas` and/or `Cloud Firestore`):**
  - Set `USER_DB_BACKEND=auto` (default): uses **MongoDB Atlas** when `MONGODB_URI` is set (zero daily read caps on leaderboards) and mirrors user profiles & top test leaderboards to **Firestore** if configured; or uses **Firestore** directly when only Firebase credentials are set (or when `USER_DB_BACKEND=firestore`).
- **Authentication (`Firebase Google Sign-In` + `Username/Password`):**
  - Add `FIREBASE_WEB_CONFIG` (or `FIREBASE_API_KEY` + `FIREBASE_PROJECT_ID`) to unlock 1-tap **Continue with Google** in the sign-in modal.
  - Add `FIREBASE_SERVICE_ACCOUNT_JSON` (or `FIREBASE_CREDENTIALS_PATH`) to connect **Cloud Firestore** + Firebase Admin SDK.
- **Security:**
  - Role-Based Access Control (Admin vs Student) — students cannot modify/delete exams or export raw answer keys.
  - Exam Mode strips answers and explanations from client payloads; grading runs server-side.
  - 90-day HMAC-SHA256 signed HTTP-only sessions + login brute-force rate limiting.

## Run Locally
1. **Install dependencies:**
   ```powershell
   python -m venv .venv
   .venv\Scripts\pip.exe install -r requirements.txt
   npm --prefix frontend install
   npm --prefix frontend run build
   ```
2. **Configure `.env`:**
   Fill in `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`, `MONGODB_URI`, `FIREBASE_WEB_CONFIG`, and `FIREBASE_SERVICE_ACCOUNT_JSON` (or `FIREBASE_CREDENTIALS_PATH`).
3. **Start server:**
   ```powershell
   .venv\Scripts\python.exe run.py
   ```
   Open `http://127.0.0.1:8000` and register (or sign in with Google) as the first user to claim Admin Studio.

## Running Tests
```powershell
.venv\Scripts\pytest.exe -v
```
