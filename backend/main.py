
import traceback
from contextlib import asynccontextmanager, AsyncExitStack

from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database import engine, Base, SessionLocal
from backend import models
from backend.models import User

from backend.restaurants import router as restaurant_router
from backend.menu import router as menu_router
from backend.cart import router as cart_router
from backend.auth import router as auth_router
from backend.orders import router as orders_router
from backend.preferences import router as preferences_router

from backend.mcp_server import mcp
from backend.agent import invoke_agent
from backend.chat_memory import get_history, save_history


# MCP LIFECYCLE

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncExitStack() as stack:
        await stack.enter_async_context(
            mcp.session_manager.run()
        )
        yield


# FASTAPI APPLICATION

app = FastAPI(
    title="Twiggy Genie",
    description=(
        "AI-powered food ordering and commerce platform "
        "with MCP integration."
    ),
    version="1.0.0",
    lifespan=lifespan
)


# DATABASE

Base.metadata.create_all(bind=engine)


# CORS

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://twiggy-genie-eight-azure.vercel.app"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"]
)


# AUTHENTICATION

security = HTTPBearer()


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)


# REGISTER API ROUTERS

app.include_router(restaurant_router)
app.include_router(menu_router)
app.include_router(cart_router)
app.include_router(auth_router)
app.include_router(orders_router)
app.include_router(preferences_router)


# BASIC ENDPOINTS

@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Genie!",
        "project": "Twiggy Genie",
        "version": "1.0.0"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "project": "Twiggy Genie"
    }


@app.get("/api/test")
def test_api():
    return {
        "message": "Frontend and backend integration is ready!",
        "success": True
    }


# AI CHAT WITH CONVERSATION MEMORY

@app.post("/api/chat")
async def chat_with_genie(
    request: ChatRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    token = credentials.credentials
    db: Session = SessionLocal()

    try:
        user = (
            db.query(User)
            .filter(User.id == token)
            .first()
        )

        if not user:
            raise HTTPException(
                status_code=401,
                detail="Invalid authentication token."
            )

        history = get_history(token)

        result = await invoke_agent(
            user_token=token,
            user_message=request.message,
            history=history,
            allow_place_order=False,
            user_profile={
                "diet": user.diet,
                "allergens": [
                    item.strip()
                    for item in (user.allergens or "").split(";")
                    if item.strip()
                ],
                "city": user.city,
                "budget": user.budget
            }
        )

        save_history(token, result["messages"])

        return {
            "success": True,
            "response": result["response"],
            "tool_activity": result["tool_activity"],
            "dish_options": result.get("dish_options", [])
        }

    except HTTPException:
        raise

    except Exception as e:
        print("Twiggy Genie Agent Error:", str(e))
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail="Twiggy Genie encountered an error."
        )

    finally:
        db.close()


# MCP STREAMABLE HTTP ENDPOINT

app.mount(
    "/",
    mcp.streamable_http_app()
)
