from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ServiceContext:
    tenant_id: int
    user_id: int
    request_id: str
    jti: str
    scopes: frozenset[str]
    kb_ids: tuple[int, ...]
    department_ids: tuple[int, ...]

    def require_scope(self, scope: str) -> None:
        if scope not in self.scopes:
            raise ValueError(f"missing scope: {scope}")

    def allows_kb(self, knowledge_base_id: int) -> bool:
        return knowledge_base_id in self.kb_ids
