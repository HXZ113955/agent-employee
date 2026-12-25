import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from app.config import Settings
from app.engine import Engine
from app.models import ObjectGrant, ServiceContext

root = Path(__file__).resolve().parents[1]
dataset = json.loads((root / "evaluation/mock_cases.json").read_text(encoding="utf-8"))
engine = Engine(Settings(app_env="test"))


def context(tenant):
    return ServiceContext(
        tenant_id=tenant,
        user_id=2,
        request_id="offline-evaluation",
        kb_ids=[3],
        scope=["rag:retrieve"],
    )


for item in dataset["documents"]:
    content = item["text"].encode()
    key = f"{item['tenant_id']}/3/{item['doc_id']}/1"
    grant = ObjectGrant(
        tenant_id=item["tenant_id"],
        kb_id=3,
        doc_id=item["doc_id"],
        document_version=1,
        object_key=key,
        download_url="http://localhost:9000/documents/" + key,
        content_sha256=hashlib.sha256(content).hexdigest(),
        filename="fixture.txt",
        visibility="TENANT",
    )
    engine.ingest(context(item["tenant_id"]), grant, content)
results = []
durations = []
for case in dataset["cases"]:
    start = perf_counter()
    nodes = engine.retrieve(context(case["tenant_id"]), case["question"], 3)
    durations.append((perf_counter() - start) * 1000)
    docs = [node.node.metadata["doc_id"] for node in nodes]
    success = case["expected_doc"] in docs if case["expected_doc"] is not None else not docs
    results.append({"tenant_id": case["tenant_id"], "retrieved_docs": docs, "passed": success})
summary = {
    "provider": "mock-char-hash-v1",
    "scope": "synthetic lexical regression only",
    "cases": len(results),
    "passed": sum(result["passed"] for result in results),
    "cross_tenant_leaks": sum(
        node.node.metadata["tenant_id"] != case["tenant_id"]
        for case in dataset["cases"]
        for node in engine.retrieve(context(case["tenant_id"]), case["question"], 3)
    ),
    "p50_retrieve_ms": float(np.percentile(durations, 50)),
    "p95_retrieve_ms": float(np.percentile(durations, 95)),
    "semantic_recall": None,
    "generation_faithfulness": None,
    "external_model_cost": 0,
    "results": results,
}
target = root / "reports/mock-evaluation.json"
target.parent.mkdir(exist_ok=True)
target.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
engine.client.close()
print(
    f"Mock regression: {summary['passed']}/{len(results)} passed; leaks={summary['cross_tenant_leaks']}"
)
if summary["passed"] != len(results) or summary["cross_tenant_leaks"]:
    raise SystemExit(1)
