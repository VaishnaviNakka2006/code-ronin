
import docker
import tempfile
import os
import shutil
import time
import threading


class DockerRunner:
    def __init__(
        self,
        image_name: str = "nexus-sandbox-python:latest",
        timeout_seconds: int = 5,
        max_output_bytes: int = 64 * 1024,
    ):
        self.client = docker.from_env()
        self.image = image_name
        self.timeout_seconds = timeout_seconds
        self.max_output_bytes = max_output_bytes
    
    
    
    
    def _monitor_output(self, container):
        chunks = []
        total_bytes = [0]
        exceeded = threading.Event()
        finished = threading.Event()
        stream_error = threading.Event()

        def read_logs():
            try:
                for chunk in container.logs(
                    stdout=True,
                    stderr=True,
                    stream=True,
                    follow=True,
                ):
                    remaining = self.max_output_bytes - total_bytes[0]

                    if len(chunk) > remaining:
                        if remaining > 0:
                            chunks.append(chunk[:remaining])
                            total_bytes[0] += remaining

                        exceeded.set()
                        try:
                            container.kill()
                        except Exception:
                            pass
                        break

                    chunks.append(chunk)
                    total_bytes[0] += len(chunk)

            except Exception:
                stream_error.set()
            finally:
                finished.set()

        reader = threading.Thread(target=read_logs, daemon=True)
        reader.start()
        return reader, chunks, exceeded, finished, stream_error




    def execute(self, code: str, stdin_input: str = "") -> str:
        temp_dir = tempfile.mkdtemp(prefix="nexus-sandbox-")
        code_path = os.path.join(temp_dir, "code.py")
        container = None

        try:
            with open(code_path, "w", encoding="utf-8") as f:
                f.write(code)

            container = self.client.containers.run(
                image=self.image,
                command=["python", "-I", "/sandbox/code.py"],
                volumes={
                    temp_dir: {
                        "bind": "/sandbox",
                        "mode": "ro",
                    }
                },
                working_dir="/sandbox",
                user="1000:1000",
                network_disabled=True,
                read_only=True,
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                pids_limit=64,
                mem_limit="256m",
                nano_cpus=500_000_000,
                tmpfs={
                    "/tmp": "rw,noexec,nosuid,size=16m",
                },
                environment={
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONUNBUFFERED": "1",
                },
                stdin_open=bool(stdin_input),
                
                log_config=docker.types.LogConfig(
                    type="json-file",
                    config={"max-size": "1m", "max-file": "1"},
                ),

                detach=True,
                remove=False,
            )

            if stdin_input:
                socket = container.attach_socket(
                    params={"stdin": 1, "stream": 1}
                )
                try:
                    socket.sendall(stdin_input.encode("utf-8"))
                finally:
                    socket.close()
            reader, chunks, exceeded, finished, stream_error = self._monitor_output(container)
            deadline = time.monotonic() + self.timeout_seconds

            while time.monotonic() < deadline:
                container.reload()
                if container.status in ("exited", "dead"):
                    break
                if exceeded.is_set():
                    break
                time.sleep(0.05)
            else:
                container.kill()
                return "TIMEOUT_ERROR"

            result = container.wait(timeout=1)
            exit_code = result.get("StatusCode", 1)

            
            
            reader.join(timeout=2)

            if reader.is_alive():
                try:
                    container.kill()
                except Exception:
                    pass
                reader.join(timeout=1)
            
            logs = b"".join(chunks).decode("utf-8", errors="replace").strip()
            
            if exceeded.is_set():
                return "OUTPUT_LIMIT_ERROR"
            if stream_error.is_set():
                return "EXECUTION_ERROR: Output stream failed"
            


            if exit_code != 0:
                if "MemoryError" in logs:
                    return "MEMORY_ERROR"
                return f"EXECUTION_ERROR: {logs or 'Program exited with an error'}"

            return logs or "NO_OUTPUT"

        except docker.errors.ImageNotFound:
            return "EXECUTION_ERROR: Sandbox image not found"
        except docker.errors.APIError:
            return "EXECUTION_ERROR: Docker could not start or manage the sandbox"
        except Exception:
            return "EXECUTION_ERROR: Sandbox execution failed"
        finally:
            if container is not None:
                try:
                    container.remove(force=True)
                except Exception:
                    pass

            shutil.rmtree(temp_dir, ignore_errors=True)

            
    # Function-test sandbox method will be added here.
    
    def execute_tests(self, user_code: str, test_cases: list) -> dict:
        """Run user code and test expressions inside the Docker sandbox."""
        import json

        harness = r'''
import json

with open("/sandbox/user_code.py", encoding="utf-8") as f:
    user_code = f.read()
with open("/sandbox/test_cases.json", encoding="utf-8") as f:
    test_cases = json.load(f)

namespace = {}
try:
    exec(compile(user_code, "<submission>", "exec"), namespace, namespace)
except Exception as exc:
    print(json.dumps({"kind": "setup_error", "error": str(exc)}))
    raise SystemExit(0)

details = []
for index, case in enumerate(test_cases, start=1):
    expected = str(case.get("expected", "")).strip()
    try:
        result = eval(
            compile(case.get("input", ""), "<test_case>", "eval"),
            namespace,
            namespace,
        )
        actual = str(result).strip()
        passed = actual == expected
    except Exception as exc:
        actual = type(exc).__name__ + ": " + str(exc)
        passed = False

    details.append({
        "test_id": index,
        "passed": passed,
        "expected": expected,
        "actual": actual,
    })

print(json.dumps({"kind": "results", "details": details}))
'''

        temp_dir = tempfile.mkdtemp(prefix="nexus-tests-")
        container = None

        try:
            with open(os.path.join(temp_dir, "harness.py"), "w", encoding="utf-8") as f:
                f.write(harness)
            with open(os.path.join(temp_dir, "user_code.py"), "w", encoding="utf-8") as f:
                f.write(user_code)
            with open(os.path.join(temp_dir, "test_cases.json"), "w", encoding="utf-8") as f:
                json.dump(test_cases, f)

            container = self.client.containers.run(
                image=self.image,
                command=["python", "-I", "/sandbox/harness.py"],
                volumes={temp_dir: {"bind": "/sandbox", "mode": "ro"}},
                working_dir="/sandbox",
                user="1000:1000",
                network_disabled=True,
                read_only=True,
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                pids_limit=64,
                mem_limit="256m",
                nano_cpus=500_000_000,
                tmpfs={"/tmp": "rw,noexec,nosuid,size=16m"},
                environment={
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONUNBUFFERED": "1",
                },
                
                log_config=docker.types.LogConfig(
                    type="json-file",
                    config={"max-size": "1m", "max-file": "1"},
                ),

                detach=True,
                remove=False,
            )

            reader, chunks, exceeded, finished, stream_error = self._monitor_output(container)

            deadline = time.monotonic() + self.timeout_seconds
            while time.monotonic() < deadline:
                container.reload()
                if container.status in ("exited", "dead"):
                    break
                time.sleep(0.05)
            else:
                container.kill()
                return {"success": False, "error": "TIMEOUT_ERROR", "details": []}

            status = container.wait(timeout=1).get("StatusCode", 1)
            reader.join(timeout=2)

            
            if reader.is_alive():
                try:
                    container.kill()
                except Exception:
                    pass
                reader.join(timeout=1)
            

            logs = b"".join(chunks).decode("utf-8", errors="replace").strip()

            if exceeded.is_set():
                return {
                    "success": False,
                    "error": "OUTPUT_LIMIT_ERROR",
                    "details": [],
                }
            if stream_error.is_set():
                return {
                    "success": False,
                    "error": "EXECUTION_ERROR",
                    "details": [],
                }

            
            if status != 0:
                return {"success": False, "error": "EXECUTION_ERROR", "details": []}

            records = [line for line in logs.splitlines() if line.strip().startswith("{")]
            if not records:
                return {"success": False, "error": "INVALID_HARNESS_OUTPUT", "details": []}

            payload = json.loads(records[-1])
            if payload.get("kind") == "setup_error":
                return {
                    "success": False,
                    "error": "CODE_ERROR: " + payload.get("error", "Unknown error"),
                    "details": [],
                }

            details = payload.get("details", [])
            passed = sum(1 for item in details if item["passed"])
            total = len(test_cases)

            return {
                "success": passed == total,
                "score": passed / total if total else 0.0,
                "tests_passed": passed,
                "total_tests": total,
                "details": details,
            }

        except Exception:
            return {"success": False, "error": "EXECUTION_ERROR", "details": []}
        finally:
            if container is not None:
                try:
                    container.remove(force=True)
                except Exception:
                    pass
            shutil.rmtree(temp_dir, ignore_errors=True)



