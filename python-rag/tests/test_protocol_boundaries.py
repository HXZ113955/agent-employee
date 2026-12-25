"""Request boundaries must fail before execution and keep signed inputs private."""

from uuid import uuid4

import jwt
import pytest
from conftest import SERVICE, document, headers
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from app.models import ObjectGrant
from app.security import BoundaryError


def _post_document_task(service, operation: str, payload: dict):
    client, _, _, _ = service
    return client.post(
        "/rag/reindex",
        json=payload | {"operation": operation},
        headers=headers(scope="rag:reindex") | {"Idempotency-Key": str(uuid4())},
    )


def _exact_length_token(claims: dict, length: int) -> str:
    # Extra signed claims are allowed, so padding exercises the real JWT boundary.
    for header_padding in ("", "x", "xx"):
        token_headers = {"kid": "j2p-v1", "synthetic_padding": header_padding}
        baseline = jwt.encode(
            claims | {"synthetic_padding": ""},
            SERVICE,
            algorithm="HS256",
            headers=token_headers,
        )
        estimate = (length - len(baseline)) * 3 // 4
        for padding_length in range(max(0, estimate - 4), estimate + 5):
            token = jwt.encode(
                claims | {"synthetic_padding": "x" * padding_length},
                SERVICE,
                algorithm="HS256",
                headers=token_headers,
            )
            if len(token) == length:
                return token
    raise AssertionError("could not create exact-length synthetic token")


@pytest.mark.parametrize("operation", ["UPSERT", "REINDEX"])
@pytest.mark.parametrize(("size", "status"), [(0, 400), (1, 401), (16384, 401), (16385, 400)])
def test_reindex_token_length_is_checked_before_object_authentication(
    service, operation, size, status
):
    token = "!" * size
    payload = document(b"synthetic boundary") | {"object_access_token": token}
    response = _post_document_task(service, operation, payload)
    assert response.status_code == status
    assert response.json()["code"] == (
        "INVALID_ARGUMENT" if status == 400 else "AUTHENTICATION_FAILED"
    )
    assert response.json()["data"] is None
    assert "object_access_token" not in response.text
    if token:
        assert token not in response.text
    assert service[1].state.security_state.jobs() == []


@pytest.mark.parametrize("operation", ["UPSERT", "REINDEX"])
def test_largest_valid_signed_reindex_token_is_accepted(service, operation):
    payload = document(b"synthetic boundary")
    claims = jwt.decode(
        payload["object_access_token"],
        SERVICE,
        algorithms=["HS256"],
        audience="object-storage",
    )
    payload["object_access_token"] = _exact_length_token(claims, 16384)
    response = _post_document_task(service, operation, payload)
    assert response.status_code == 202
    assert response.json()["accepted"] is True
    assert payload["object_access_token"] not in response.text
    assert len(service[1].state.security_state.jobs()) == 1


@pytest.mark.parametrize("operation", ["UPSERT", "REINDEX"])
@pytest.mark.parametrize("field", ["document_id", "document_version", "object_access_token"])
@pytest.mark.parametrize("explicit_null", [False, True])
def test_reindex_requires_document_context_before_acceptance(
    service, operation, field, explicit_null
):
    payload = document(b"synthetic boundary")
    private_token = payload["object_access_token"]
    if explicit_null:
        payload[field] = None
    else:
        payload.pop(field)
    response = _post_document_task(service, operation, payload)
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_ARGUMENT"
    assert private_token not in response.text
    assert "input" not in response.text
    assert service[1].state.security_state.jobs() == []


def test_delete_without_object_context_is_still_accepted(service):
    response = _post_document_task(service, "DELETE", {"task_id": 5, "knowledge_base_id": 3})
    assert response.status_code == 202
    assert response.json()["accepted"] is True


@pytest.mark.parametrize(
    "filename",
    [
        "",
        "a" * 252 + ".txt",
        "folder/policy.txt",
        "folder\\policy.txt",
        "policy\x00.txt",
        "policy\t.txt",
        "policy.txt\n",
        "policy\r.txt",
        "policy\x7f.txt",
        "policy\x85.txt",
        "policy\x9f.txt",
    ],
)
def test_invalid_signed_object_filename_is_rejected_and_not_echoed(service, filename):
    client, application, _, _ = service
    payload = document(b"synthetic boundary", filename=filename)
    response = client.post(
        "/rag/documents",
        json=payload,
        headers=headers(scope="rag:documents") | {"Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"
    assert response.json()["message"] == "object authorization mismatch"
    assert payload["object_access_token"] not in response.text
    assert application.state.security_state.jobs() == []


@pytest.mark.parametrize("filename", ["合成报销制度.txt", "界" * 251 + ".txt"])
def test_valid_unicode_filename_at_maximum_length_is_accepted(service, filename):
    client, _, _, _ = service
    response = client.post(
        "/rag/documents",
        json=document(b"synthetic boundary", filename=filename),
        headers=headers(scope="rag:documents") | {"Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 202


@pytest.mark.parametrize(
    ("visibility", "owner"), [("USER", "user_id"), ("DEPARTMENT", "department_id")]
)
def test_visibility_requires_an_owner_in_the_signed_grant(service, visibility, owner):
    client, _, _, _ = service
    payload = document(b"synthetic boundary", visibility=visibility)
    claims = jwt.decode(
        payload["object_access_token"],
        SERVICE,
        algorithms=["HS256"],
        audience="object-storage",
    )
    with pytest.raises(ValidationError):
        ObjectGrant.model_validate({key: claims[key] for key in ObjectGrant.model_fields})
    response = client.post(
        "/rag/documents",
        json=payload,
        headers=headers(scope="rag:documents") | {"Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"
    assert payload["object_access_token"] not in response.text
    assert claims[owner] is None


@pytest.mark.parametrize(
    ("visibility", "owner", "department"), [("USER", 7, None), ("DEPARTMENT", None, 9)]
)
def test_signed_visibility_owner_does_not_have_to_equal_the_caller(
    service, visibility, owner, department
):
    client, application, _, _ = service
    response = client.post(
        "/rag/documents",
        json=document(
            b"synthetic boundary", visibility=visibility, owner=owner, department=department
        ),
        headers=headers(scope="rag:documents") | {"Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 202
    job = application.state.security_state.read_job("tenant:1:task:5:execution")
    assert job["grant"]["user_id"] == owner
    assert job["grant"]["department_id"] == department


def test_filename_schema_rejects_trailing_newline_and_c1_control():
    schema = ObjectGrant.model_json_schema()["properties"]["filename"]
    validator = Draft202012Validator(schema)
    validator.validate("合成报销制度.txt")
    assert not validator.is_valid("policy.txt\n")
    assert not validator.is_valid("policy\x85.txt")


def test_object_url_validation_retains_filename_defense_for_unvalidated_copy(service):
    _, application, _, _ = service
    payload = document(b"synthetic boundary")
    claims = jwt.decode(
        payload["object_access_token"],
        SERVICE,
        algorithms=["HS256"],
        audience="object-storage",
    )
    grant = ObjectGrant.model_validate({key: claims[key] for key in ObjectGrant.model_fields})
    with pytest.raises(BoundaryError) as failure:
        application.state.worker.objects.validate_url(
            grant.model_copy(update={"filename": "bad\n.txt"})
        )
    assert failure.value.code == "INVALID_ARGUMENT"
    assert failure.value.status == 400
