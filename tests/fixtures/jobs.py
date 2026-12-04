"""Shared API assertions; importing this module does not create an application."""

import time

import pytest


def wait_job(client, identifier, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/api/jobs/{identifier}")
        assert response.status_code == 200
        job = response.json()
        if job["status"] in ("done", "partial", "failed", "cancelled"):
            return job
        time.sleep(0.025)
    pytest.fail("Задание не завершилось вовремя")


def submit(client, files, target, options="{}"):
    response = client.post(
        "/api/jobs", files=[("files", item) for item in files], data={"target": target, "options": options}
    )
    assert response.status_code == 202, response.text
    return wait_job(client, response.json()["id"])


def result_bytes(client, job, index=0):
    item = job["outputs"][index]
    response = client.get(f"/api/jobs/{job['id']}/files/{item['id']}")
    assert response.status_code == 200
    return response.content
