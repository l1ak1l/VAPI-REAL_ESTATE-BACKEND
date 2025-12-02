from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routes import calls, webhook
import logging

app = FastAPI(
    title="Real Estate Voice Agent API",
    description="API for managing Vapi call artifacts, transcripts, and recordings",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Basic logging configuration for webhook / real-time events
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("vapi_calls.log"),
        logging.StreamHandler(),
    ],
)

# Include routers
app.include_router(calls.router)
app.include_router(webhook.router)


@app.get("/")
async def root():
    return {
        "message": "Real Estate Voice Agent API",
        "version": "0.1.0",
        "docs": "/docs",
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy"}
