# Verification Matrix

Status labels follow the project standard: `Implemented`, `Unit-test verified`, `Integration-test verified`, `Mock-verified`, `Lint verified`, `Build verified`, `Simulation verified`, `Not verified`.

| Feature | Verification Target | Status |
| :--- | :--- | :--- |
| Password hashing & JWT auth | `backend/tests/test_auth_and_models.py` | Unit-test verified, Integration-test verified |
| Operational Transformation (TP1 + seeded convergence) | `backend/tests/test_ot.py` | Unit-test verified, Simulation verified |
| Workspaces, memberships & role matrix | `backend/tests/test_rest_and_roles.py` | Integration-test verified |
| Document ops catch-up & concurrency | `backend/tests/test_rest_and_roles.py` | Integration-test verified |
| WebSocket protocol, presence, chat & room isolation | `backend/tests/test_ws_and_safety.py` | Integration-test verified |
| WebSocket Origin, auth timeout, size & rate limits | `backend/tests/test_ws_and_safety.py` | Integration-test verified |
| Mock AI provider (`mock, no LLM`) & prompt-injection safety | `backend/tests/test_ai.py` | Mock-verified, Integration-test verified |
| Env-gated OpenAI provider (HTTP mocked) | `backend/tests/test_ai.py::test_openai_provider_with_mocked_http` | Mock-verified |
| Frontend diff/op helpers | `frontend/src/__tests__/diffOp.test.ts` | Unit-test verified |
| Frontend WebSocket hook & backoff reconnect | `frontend/src/__tests__/useDocumentSocket.test.ts` | Mock-verified |
| Frontend viewer mode, XSS inertness & AI Apply | `frontend/src/__tests__/components.test.tsx` | Unit-test verified |
| Backend lint (`ruff`) & TypeScript/Vite production build | `ruff check`, `npm run build` | Lint verified, Build verified |
| PostgreSQL integration (`test_postgres.py`) | `backend/tests/test_postgres.py` (skipped on SQLite) | Not verified |
| Live LLM run / Docker / Redis horizontal scaling / live cursors / history UI | Pending (COULD tier) | Not verified |
