from pathlib import Path

from app.config import Settings
from app.security import Tokens
from app.state import State

target = Path(__file__).resolve().parents[2] / "java-api/target"
request_id, token = (target / "interop-j2p.txt").read_text(encoding="utf-8").splitlines()
tokens = Tokens(
    Settings(
        app_env="test",
        jwt_service_secret="j2p-test-key-0123456789012345678901234567890",
        jwt_callback_secret="p2j-test-key-0123456789012345678901234567890",
    ),
    State(),
)
context = tokens.service(token, request_id, "rag:retrieve", {})
assert context.tenant_id == 1 and context.user_id == 2 and context.kb_ids == [3]
(target / "interop-p2j.txt").write_text(
    request_id + "\n" + tokens.callback(context), encoding="utf-8"
)
print("Java-issued identity accepted by Python; Python callback fixture prepared")
