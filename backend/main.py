import os
import time
from typing import List, Optional
import httpx
import ydb
import ydb.iam
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="UrFU Digital Campus Access API (Serverless YDB)", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

YDB_ENDPOINT = os.getenv("YDB_ENDPOINT", "")
YDB_DATABASE = os.getenv("YDB_DATABASE", "")
SERVERLESS_FUNCTION_URL = os.getenv("SERVERLESS_FUNCTION_URL", "")

driver: Optional[ydb.Driver] = None
pool: Optional[ydb.SessionPool] = None


def get_ydb_pool() -> ydb.SessionPool:
    global driver, pool
    if pool is None:
        credentials = ydb.iam.MetadataUrlCredentials()
        driver_config = ydb.DriverConfig(
            endpoint=YDB_ENDPOINT,
            database=YDB_DATABASE,
            credentials=credentials,
        )
        driver = ydb.Driver(driver_config)
        driver.wait(timeout=10, fail_fast=True)
        pool = ydb.SessionPool(driver)
    return pool


def init_db():
    if not YDB_ENDPOINT or not YDB_DATABASE:
        print("YDB_ENDPOINT or YDB_DATABASE not set — skipping DB init")
        return

    session_pool = get_ydb_pool()

    def create_table(session: ydb.Session):
        session.execute_scheme(
            """
            CREATE TABLE IF NOT EXISTS access_passes (
                id Uint64,
                room_or_pass Utf8,
                building Utf8,
                access_type Utf8,
                status Utf8,
                holder Utf8,
                PRIMARY KEY (id)
            );
            """
        )

    session_pool.retry_operation_sync(create_table)


@app.on_event("startup")
def startup_event():
    init_db()


class AccessCreate(BaseModel):
    room_or_pass: str
    building: str = "ИРИТ-РТФ (Мира, 32)"
    access_type: str = "Ключ от аудитории"
    status: str = "available"
    holder: str = ""


class AccessUpdate(BaseModel):
    room_or_pass: Optional[str] = None
    building: Optional[str] = None
    access_type: Optional[str] = None
    status: Optional[str] = None
    holder: Optional[str] = None


class AccessOut(BaseModel):
    id: int
    room_or_pass: str
    building: str
    access_type: str
    status: str
    holder: str


async def notify_serverless(event: str, payload: dict):
    if not SERVERLESS_FUNCTION_URL:
        return
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            await client.post(
                SERVERLESS_FUNCTION_URL,
                json={"event": event, "data": payload},
            )
    except Exception as e:
        print(f"Serverless call failed (ignored): {e}")


def row_to_dict(row) -> dict:
    return {
        "id": int(row.id),
        "room_or_pass": str(row.room_or_pass),
        "building": str(row.building),
        "access_type": str(row.access_type),
        "status": str(row.status),
        "holder": str(row.holder),
    }


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "Digital Campus Access", "database": "YDB Serverless"}


@app.post("/api/passes", response_model=AccessOut, status_code=201)
async def create_pass(item: AccessCreate):
    session_pool = get_ydb_pool()
    new_id = int(time.time() * 1000)

    def callee(session: ydb.Session):
        query = """
        DECLARE $id AS Uint64;
        DECLARE $room_or_pass AS Utf8;
        DECLARE $building AS Utf8;
        DECLARE $access_type AS Utf8;
        DECLARE $status AS Utf8;
        DECLARE $holder AS Utf8;

        UPSERT INTO access_passes (id, room_or_pass, building, access_type, status, holder)
        VALUES ($id, $room_or_pass, $building, $access_type, $status, $holder);
        """
        prepared = session.prepare(query)
        session.transaction().execute(
            prepared,
            {
                "$id": new_id,
                "$room_or_pass": item.room_or_pass,
                "$building": item.building,
                "$access_type": item.access_type,
                "$status": item.status,
                "$holder": item.holder,
            },
            commit_tx=True,
        )

    session_pool.retry_operation_sync(callee)
    result = {
        "id": new_id,
        "room_or_pass": item.room_or_pass,
        "building": item.building,
        "access_type": item.access_type,
        "status": item.status,
        "holder": item.holder,
    }
    await notify_serverless("key_or_pass_registered", result)
    return result


@app.get("/api/passes", response_model=List[AccessOut])
def read_all_passes():
    session_pool = get_ydb_pool()

    def callee(session: ydb.Session):
        res = session.transaction().execute(
            "SELECT id, room_or_pass, building, access_type, status, holder FROM access_passes ORDER BY id DESC;",
            commit_tx=True,
        )
        return [row_to_dict(r) for r in res[0].rows]

    return session_pool.retry_operation_sync(callee)


@app.get("/api/passes/{item_id}", response_model=AccessOut)
def read_pass(item_id: int):
    session_pool = get_ydb_pool()

    def callee(session: ydb.Session):
        query = """
        DECLARE $id AS Uint64;
        SELECT id, room_or_pass, building, access_type, status, holder FROM access_passes WHERE id = $id;
        """
        prepared = session.prepare(query)
        res = session.transaction().execute(prepared, {"$id": item_id}, commit_tx=True)
        rows = res[0].rows
        return row_to_dict(rows[0]) if rows else None

    found = session_pool.retry_operation_sync(callee)
    if not found:
        raise HTTPException(status_code=404, detail="Access record not found")
    return found


@app.put("/api/passes/{item_id}", response_model=AccessOut)
async def update_pass(item_id: int, item: AccessUpdate):
    existing = read_pass(item_id)
    updated_data = {
        "id": item_id,
        "room_or_pass": item.room_or_pass if item.room_or_pass is not None else existing["room_or_pass"],
        "building": item.building if item.building is not None else existing["building"],
        "access_type": item.access_type if item.access_type is not None else existing["access_type"],
        "status": item.status if item.status is not None else existing["status"],
        "holder": item.holder if item.holder is not None else existing["holder"],
    }

    session_pool = get_ydb_pool()

    def callee(session: ydb.Session):
        query = """
        DECLARE $id AS Uint64;
        DECLARE $room_or_pass AS Utf8;
        DECLARE $building AS Utf8;
        DECLARE $access_type AS Utf8;
        DECLARE $status AS Utf8;
        DECLARE $holder AS Utf8;

        UPSERT INTO access_passes (id, room_or_pass, building, access_type, status, holder)
        VALUES ($id, $room_or_pass, $building, $access_type, $status, $holder);
        """
        prepared = session.prepare(query)
        session.transaction().execute(
            prepared,
            {
                "$id": updated_data["id"],
                "$room_or_pass": updated_data["room_or_pass"],
                "$building": updated_data["building"],
                "$access_type": updated_data["access_type"],
                "$status": updated_data["status"],
                "$holder": updated_data["holder"],
            },
            commit_tx=True,
        )

    session_pool.retry_operation_sync(callee)
    await notify_serverless("access_status_changed", updated_data)
    return updated_data


@app.delete("/api/passes/{item_id}")
async def delete_pass(item_id: int):
    existing = read_pass(item_id)
    session_pool = get_ydb_pool()

    def callee(session: ydb.Session):
        query = """
        DECLARE $id AS Uint64;
        DELETE FROM access_passes WHERE id = $id;
        """
        prepared = session.prepare(query)
        session.transaction().execute(prepared, {"$id": item_id}, commit_tx=True)

    session_pool.retry_operation_sync(callee)
    await notify_serverless("access_record_deleted", existing)
    return {"status": "deleted", "id": item_id}
