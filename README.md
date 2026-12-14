# ProofKit AI

**Turn project requirements into tasks—and track what you can actually prove.**

ProofKit AI turns a project brief into actionable tasks, then keeps implementation status separate from evidence-backed verification.

## MVP workflow
1. Paste requirements and analyze them with Gemini (or the built-in fallback when no API key is configured).
2. Review extracted features, priorities, and acceptance criteria.
3. Create a task board: To Do, In Progress, Done.
4. Record a manual test result and evidence note for each task.
5. Track Verified, Failed, and Unverified separately.
6. Generate a report with a README draft and demo checklist.

A task marked Done is not automatically Verified. Verification requires a passing result and non-empty evidence. ProofKit records developer-submitted evidence; it does not independently certify software or execute arbitrary code.

## Stack
React + TypeScript + Vite · FastAPI · Google Gemini API · SQLite

## Local setup
Backend:
```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Optional: copy .env.example to .env and set GEMINI_API_KEY
uvicorn app:app --reload --port 8000
```
Frontend (repository root, second terminal):
```bash
npm install
npm run dev
```
Vite proxies /api to localhost:8000.

## Deploy
Vercel configuration is included. Set GEMINI_API_KEY in project environment variables. The included SQLite database uses ephemeral serverless storage; data may reset between instances. Connect a managed database before production use.

## API
GET /api/health · POST /api/analyze · POST /api/projects · GET /api/projects/{id} · PATCH /api/tasks/{id} · POST /api/tasks/{id}/verify · GET /api/projects/{id}/report

## Security
Never commit real API keys. See backend/.env.example.

Devpost: https://devpost.com/software/proofkit-ai
