"""Start the opt-in synthetic DeepSeek RAG API using an explicit ignored env file."""

import argparse
from pathlib import Path

import uvicorn

from app.config import Settings
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env.deepseek.local")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        settings = Settings.from_env_file(args.env_file)
    except Exception:  # noqa: BLE001 - settings parsing may contain raw env credentials
        parser.exit(1, "DeepSeek configuration invalid; error details withheld.\n")
    if settings.llm_provider != "deepseek" or not settings.jwt_service_secret:
        parser.error("DeepSeek config and Java service JWT secret are required")
    try:
        application = create_app(settings)
    except Exception:  # noqa: BLE001 - infrastructure URLs may contain credentials
        parser.exit(1, "RAG initialization failed; error details withheld.\n")
    try:
        assert application.state.engine.generator
        application.state.engine.generator.preflight()
    except Exception:  # noqa: BLE001 - no credential-bearing provider exception at CLI
        application.state.engine.generator.close()
        application.state.engine.client.close()
        parser.exit(1, "DeepSeek model preflight failed; check local configuration.\n")
    uvicorn.run(application, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
