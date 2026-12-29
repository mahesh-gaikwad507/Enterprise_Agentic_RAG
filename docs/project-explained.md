# The project in simple words

## What is it?
A secure AI assistant that will answer HR questions from company documents.
Example: "How many leave days do I get?" It answers and shows which document the answer came from.

It is a **prototype**, not a production system. It uses only made-up data.

## What problem does it solve?
Companies want AI to answer from their own documents, but:
- One company must never see another company's data.
- An employee must not see documents meant only for HR.
- The AI must not make up answers.

## What works today (Phase 1)
- A user signs in.
- The system knows which company the user belongs to from the sign-in token.
- A signed-in user can send a question to Google Gemini and get a reply.
- Every question is recorded (who and when, not what was asked).
- If the AI service fails, the user gets a safe error message.

**Not built yet:** document upload, search, answers with sources, and web screens.
So today it cannot answer from HR documents.

## How one question travels today
1. The user signs in with **Keycloak** and gets a token (a digital pass).
2. The user sends the question and the token to the **API**.
3. The API checks that the token is real and not expired.
4. The API saves an audit record in **PostgreSQL**.
5. The API sends the question to the **LiteLLM gateway**.
6. The gateway calls **Gemini**.
7. The answer comes back, marked "not based on documents".

## Tools used and why
| Tool | Simple meaning |
|---|---|
| FastAPI | The server that receives requests |
| Keycloak | Handles login |
| PostgreSQL | The database |
| Alembic | Creates and updates database tables |
| LiteLLM | One doorway to AI models, so the model can be changed easily |
| Gemini (gemini-3.5-flash-lite) | The AI model, free tier |
| Docker Compose | Starts everything with one command |
| OpenTelemetry | Shows the steps and time taken for each request |
| GitHub Actions | Tests the code automatically on every push |

## How it is kept safe
- **Company separation:** the database itself blocks one company from reading another's records (row-level security).
- **No trust in user input:** the company comes from the token, never from what the user types.
- **No audit, no AI:** if the record cannot be saved, the model is not called.
- **No secrets in code or logs:** keys are stored in a file outside the project.
- **Private services:** the database and gateway cannot be reached directly from outside Docker.

## How it was tested
- 22 automated tests of the API, using fake AI replies.
- 7 end-to-end checks on the running system.
- 7 checks that company separation works in the database.
- A search of the logs for passwords and keys: none found.

## What comes next
| Phase | What it adds |
|---|---|
| 2 | Upload documents, search them, answer with sources, say "not found" |
| 3 | Agents for questions that need several steps |
| 4 | More security: personal data detection, guardrails |
| 5 | Measuring how accurate the answers are |
| 6 | Speed and failure handling |
| 7 | Release preparation |

## Explain it in 30 seconds
"I am building a secure HR assistant for more than one company. So far I have the foundation: login, company data separation in the database, an AI gateway, tracing and automated tests, all running in Docker. Next I will add document search with answers that show their source."

## Questions you may be asked
**Why use a gateway?** To change AI providers without changing the API, and to keep the provider key in one place.

**Why row-level security?** If the application code has a mistake, the database still blocks other companies' rows.

**Why is it not production-ready?** Keycloak runs in development mode, it has not been load tested, and the free AI tier is not suitable for real company data.

**Does it use RAG yet?** Not yet. RAG (searching documents and giving them to the AI) is Phase 2.
