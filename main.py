# main.py
import asyncio
from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse
import httpx
from typing import List, Dict

app = FastAPI(title="Simple Messages Search API")

# Global index
index: List[Dict] = []

# Upstream API base URL
UPSTREAM_URL = "https://november7-730026606190.europe-west1.run.app/messages/"

# Max pages to try fetching at startup
MAX_PAGES = 10
PAGE_SIZE = 100


async def fetch_page(client: httpx.AsyncClient, skip: int = 0, limit: int = PAGE_SIZE):
    try:
        response = await client.get(UPSTREAM_URL, params={"skip": skip, "limit": limit}, timeout=10)
        if response.status_code == 200:
            return response.json().get("items", [])
        else:
            print(f"HTTP {response.status_code} for skip={skip}, limit={limit}")
            return []
    except Exception as e:
        print(f"Error fetching page skip={skip}: {e}")
        return []


async def build_index(max_pages: int = MAX_PAGES):
    """
    Build or update the global index by fetching messages from upstream API.
    Stops if a page fetch returns no items or HTTP errors occur.
    """
    global index
    new_index: List[Dict] = []
    async with httpx.AsyncClient() as client:
        for page in range(max_pages):
            skip = page * PAGE_SIZE
            items = await fetch_page(client, skip=skip)
            if not items:
                print(f"Stopping paging at skip={skip}")
                break
            new_index.extend(items)
    index = new_index
    print(f"Index built: {len(index)} messages")


@app.on_event("startup")
async def startup_event():
    """
    Attempt to build the full index at startup, but don't fail if upstream errors occur.
    """
    try:
        await build_index()
    except Exception as e:
        print(f"Indexing failed at startup: {e}")


@app.get("/healthz")
async def healthz():
    """
    Health check endpoint.
    Returns the number of indexed messages.
    """
    return JSONResponse({"status": "ok", "indexed": len(index)})


@app.get("/search")
async def search(
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    per_page: int = Query(10, ge=1, le=100),
):
    """
    Search messages by text query with pagination.
    Builds a small partial index on demand if the index is empty.
    """
    global index
    # Build partial index if empty
    if not index:
        print("Index empty, building partial index on demand...")
        try:
            await build_index(max_pages=2)  # fetch first 2 pages
        except Exception as e:
            print(f"Partial indexing failed: {e}")

    # Case-insensitive search in messages
    filtered = [msg for msg in index if q.lower() in msg.get("message", "").lower()]
    total = len(filtered)

    # Pagination
    start = (page - 1) * per_page
    end = start + per_page
    paginated = filtered[start:end]

    return {"total": total, "items": paginated}


@app.get("/")
async def root():
    """
    Optional root endpoint for Render to avoid 404.
    """
    return JSONResponse({"message": "Welcome to Simple Messages Search API. Use /search?q=... to search messages."})
