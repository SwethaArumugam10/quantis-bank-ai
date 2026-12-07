from functools import lru_cache
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from app.config.settings import settings

@lru_cache
def get_checkpointer() -> PostgresSaver:
    pool = ConnectionPool(
        conninfo=settings.checkpoint_dsn,
        max_size=5,
        kwargs={"autocommit": True, "row_factory": dict_row},   # required by PostgresSaver
        open=True,
    )
    saver = PostgresSaver(pool)
    saver.setup()          # creates the checkpoint tables if missing; safe to repeat
    return saver