import docker

client = docker.from_env()

container = client.containers.run(
    image="nexus-sandbox-python:latest",
    command=["python", "-I", "-c", "print('log rotation check')"],
    network_disabled=True,
    read_only=True,
    cap_drop=["ALL"],
    security_opt=["no-new-privileges:true"],
    mem_limit="256m",
    nano_cpus=500_000_000,
    log_config=docker.types.LogConfig(
        type="json-file",
        config={"max-size": "1m", "max-file": "1"},
    ),
    detach=True,
    remove=False,
)

try:
    container.wait(timeout=5)
    container.reload()
    print("Logging configuration:")
    print(container.attrs["HostConfig"]["LogConfig"])
    print("Container status:", container.status)
finally:
    container.remove(force=True)
