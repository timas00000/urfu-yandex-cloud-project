import os
import sqlite3
from typing import List, Optional
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="UrFU Cloud Project API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PATH = os.getenv("DB_PATH", "tasks.db")
SERVERLESS_FUNCTION_URL = os.getenv("SERVERLESS_FUNCTION_URL", "")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                is_done BOOLEAN NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()


@app.on_event("startup")
def startup_event():
    init_db()


class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = ""
    is_done: bool = False


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    is_done: Optional[bool] = None


class TaskOut(BaseModel):
    id: int
    title: str
    description: str
    is_done: bool


async def notify_serverless(event: str, task_data: dict):
    if not SERVERLESS_FUNCTION_URL:
        return
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            await client.post(
                SERVERLESS_FUNCTION_URL,
                json={"event": event, "data": task_data},
            )
    except Exception as e:
        print(f"Serverless call failed (ignored): {e}")


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/api/tasks", response_model=TaskOut, status_code=201)
async def create_task(task: TaskCreate):
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO tasks (title, description, is_done) VALUES (?, ?, ?)",
            (task.title, task.description, int(task.is_done)),
        )
        conn.commit()
        task_id = cursor.lastrowid
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()

    result = dict(row)
    result["is_done"] = bool(result["is_done"])
    await notify_serverless("task_created", result)
    return result


@app.get("/api/tasks", response_model=List[TaskOut])
def read_tasks():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()
    return [
        {
            "id": r["id"],
            "title": r["title"],
            "description": r["description"],
            "is_done": bool(r["is_done"]),
        }
        for r in rows
    ]


@app.get("/api/tasks/{task_id}", response_model=TaskOut)
def read_task(task_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Task not found")
    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "is_done": bool(row["is_done"]),
    }


@app.put("/api/tasks/{task_id}", response_model=TaskOut)
def update_task(task_id: int, task: TaskUpdate):
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Task not found")

        new_title = task.title if task.title is not None else existing["title"]
        new_desc = task.description if task.description is not None else existing["description"]
        new_done = int(task.is_done) if task.is_done is not None else existing["is_done"]

        conn.execute(
            "UPDATE tasks SET title = ?, description = ?, is_done = ? WHERE id = ?",
            (new_title, new_desc, new_done, task_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()

    return {
        "id": updated["id"],
        "title": updated["title"],
        "description": updated["description"],
        "is_done": bool(updated["is_done"]),
    }


@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: int):
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Task not found")
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
    return {"status": "deleted", "id": task_id}
