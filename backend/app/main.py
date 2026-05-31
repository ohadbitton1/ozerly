from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from app.core.auth import initialize_firebase
from app.core.config import settings
from app.core.database import engine
from app.core.schema_check import assert_qa_sessions_schema
from app.api.v1.admin_router import router as admin_router
from app.api.v1.users_router import router as users_router
from app.api.v1.documents_router import router as documents_router
from app.api.v1.qa_router import router as qa_router
from app.api.v1.worker_router import router as worker_router
from app.api.v1.proactive_router import router as proactive_router  # Phase 4 — Plan 04-03
from app.api.v1.notifications_router import router as notifications_router  # Phase 4 — Plan 04-04
from app.api.v1.actions_router import router as actions_router  # Phase 4 — Plan 04-05


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=logging.INFO)
    initialize_firebase()
    if settings.startup_schema_check:
        await assert_qa_sessions_schema(engine)
    from llama_index.core import Settings as LlamaSettings
    from llama_index.embeddings.openai import OpenAIEmbedding
    from llama_index.llms.openai import OpenAI
    LlamaSettings.llm = OpenAI(model="gpt-4o-mini", temperature=0.0, max_tokens=1024)
    LlamaSettings.embed_model = OpenAIEmbedding(model="text-embedding-3-small")
    yield


app = FastAPI(title="Ozerly API", version="1.0.0", lifespan=lifespan)
app.include_router(admin_router)
app.include_router(users_router)
app.include_router(documents_router)
app.include_router(qa_router)
app.include_router(worker_router)
app.include_router(proactive_router)  # Phase 4 — Plan 04-03
app.include_router(notifications_router)  # Phase 4 — Plan 04-04
app.include_router(actions_router)  # Phase 4 — Plan 04-05
