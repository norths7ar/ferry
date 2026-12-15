from local_service import Instance, Service

from backend.config import DEFAULT_PORT, PROJECT_ROOT, SERVICE_ID, RuntimeConfig
lazy from backend.app import serve_backend


def run(instance: Instance) -> None:
    serve_backend(RuntimeConfig(host=instance.host, port=instance.port, data_dir=instance.data_dir))


if __name__ == "__main__":
    raise SystemExit(
        Service(
            name=SERVICE_ID,
            root=PROJECT_ROOT,
            port=DEFAULT_PORT,
            env_prefix="FERRY",
            run=run,
        ).cli()
    )
