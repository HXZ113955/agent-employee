"""Exercise the lease/CAS Lua fence against the isolated real Redis server."""

import os
from time import time_ns
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet

from app.security import BoundaryError
from app.state import State


@pytest.mark.skipif(
    os.environ.get("RUN_LIVE_INFRA") != "1", reason="requires isolated test Compose stack"
)
def test_real_redis_rejects_stale_owner_snapshot_and_expired_inbox():
    tenant = time_ns()
    state = State("redis://127.0.0.1:16379/15", Fernet.generate_key().decode())
    key = f"tenant:{tenant}:task:5:execution"
    lease_key = f"tenant:{tenant}:kb:3:lease"
    try:
        state.submit(
            {"tenant_id": tenant, "user_id": 2, "request_id": str(uuid4())},
            {"task_id": 5, "knowledge_base_id": 3, "operation": "DELETE"},
            None,
            str(uuid4()),
            600,
        )
        first_owner = state.acquire(lease_key)
        assert first_owner
        stale = state.read_job(key)
        completed = state.read_job(key)
        completed["status"] = "SUCCESS"
        state.save_job(completed, 600, (lease_key, first_owner))
        with pytest.raises(BoundaryError, match="snapshot lost"):
            state.save_job(stale, 600, (lease_key, first_owner))
        state.release(lease_key, first_owner)
        second_owner = state.acquire(lease_key)
        assert second_owner
        with pytest.raises(BoundaryError, match="lease lost"):
            state.fence_delete(tenant, 3, None, 600, (lease_key, first_owner))
        assert state.epochs(tenant, 3, None) == ["0", "0"]
        with pytest.raises(BoundaryError, match="snapshot lost"):
            state.save_job(completed, 600, (lease_key, first_owner))
        assert state.read_job(key)["status"] == "SUCCESS"
        state.redis.expireat(key, 1)
        assert state.get(lease_key) == second_owner
        with pytest.raises(BoundaryError, match="snapshot lost"):
            state.save_job(completed, 600, (lease_key, second_owner))
        assert state.read_job(key) is None
    finally:
        for own_key in state.redis.scan_iter(f"tenant:{tenant}:*"):
            state.redis.delete(own_key)
        state.redis.close()
