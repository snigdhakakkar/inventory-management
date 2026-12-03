"""
Tests for tasks API endpoints.
"""
import pytest

import mock_data


@pytest.fixture(autouse=True)
def clear_tasks():
    """Keep tests isolated: tasks live in shared in-memory state."""
    mock_data.tasks.clear()
    yield
    mock_data.tasks.clear()


def create_task(client, **overrides):
    payload = {"title": "Review stock", "priority": "high", "dueDate": "2025-10-08"}
    payload.update(overrides)
    return client.post("/api/tasks", json=payload)


class TestTasksEndpoints:
    """Test suite for task endpoints."""

    def test_get_tasks_empty(self, client):
        """Test that no tasks are returned before any are created."""
        response = client.get("/api/tasks")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_task(self, client):
        """Test creating a task returns the expected structure."""
        response = create_task(client)
        assert response.status_code == 201

        task = response.json()
        assert isinstance(task["id"], str)
        assert task["title"] == "Review stock"
        assert task["priority"] == "high"
        assert task["dueDate"] == "2025-10-08"
        assert task["status"] == "pending"

    def test_create_task_trims_title(self, client):
        """Test that surrounding whitespace is removed from the title."""
        response = create_task(client, title="  Approve order  ")
        assert response.status_code == 201
        assert response.json()["title"] == "Approve order"

    def test_create_task_default_priority(self, client):
        """Test that priority defaults to medium when omitted."""
        response = client.post("/api/tasks", json={"title": "No priority", "dueDate": "2025-10-08"})
        assert response.status_code == 201
        assert response.json()["priority"] == "medium"

    def test_created_task_ids_are_unique_strings(self, client):
        """Test that ids are unique and never reused after a delete."""
        first = create_task(client).json()
        client.delete(f"/api/tasks/{first['id']}")
        second = create_task(client).json()
        third = create_task(client).json()

        assert len({first["id"], second["id"], third["id"]}) == 3

    def test_get_tasks_newest_first(self, client):
        """Test that tasks are returned newest first."""
        create_task(client, title="First")
        create_task(client, title="Second")

        response = client.get("/api/tasks")
        assert response.status_code == 200
        assert [t["title"] for t in response.json()] == ["Second", "First"]

    def test_create_task_blank_title(self, client):
        """Test that a blank title is rejected."""
        response = create_task(client, title="   ")
        assert response.status_code == 400
        assert "detail" in response.json()

    def test_create_task_empty_title(self, client):
        """Test that an empty title fails validation."""
        response = create_task(client, title="")
        assert response.status_code == 422

    def test_create_task_invalid_priority(self, client):
        """Test that an unknown priority fails validation."""
        response = create_task(client, priority="urgent")
        assert response.status_code == 422

    def test_create_task_invalid_due_date(self, client):
        """Test that a malformed due date is rejected."""
        response = create_task(client, dueDate="10/08/2025")
        assert response.status_code == 400
        assert "dueDate" in response.json()["detail"]

    def test_create_task_missing_due_date(self, client):
        """Test that a missing due date fails validation."""
        response = client.post("/api/tasks", json={"title": "No date"})
        assert response.status_code == 422

    def test_toggle_task(self, client):
        """Test toggling a task back and forth between pending and completed."""
        task_id = create_task(client).json()["id"]

        response = client.patch(f"/api/tasks/{task_id}")
        assert response.status_code == 200
        assert response.json()["status"] == "completed"
        assert response.json()["id"] == task_id

        response = client.patch(f"/api/tasks/{task_id}")
        assert response.json()["status"] == "pending"

    def test_toggle_persists(self, client):
        """Test that a toggled status is visible in the task list."""
        task_id = create_task(client).json()["id"]
        client.patch(f"/api/tasks/{task_id}")

        tasks = client.get("/api/tasks").json()
        assert tasks[0]["status"] == "completed"

    def test_toggle_nonexistent_task(self, client):
        """Test toggling a task that doesn't exist."""
        response = client.patch("/api/tasks/nonexistent-999")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_delete_task(self, client):
        """Test deleting a task removes it from the list."""
        keep = create_task(client, title="Keep").json()
        remove = create_task(client, title="Remove").json()

        response = client.delete(f"/api/tasks/{remove['id']}")
        assert response.status_code == 200

        remaining = client.get("/api/tasks").json()
        assert [t["id"] for t in remaining] == [keep["id"]]

    def test_delete_nonexistent_task(self, client):
        """Test deleting a task that doesn't exist."""
        response = client.delete("/api/tasks/nonexistent-999")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_delete_task_twice(self, client):
        """Test that deleting an already deleted task returns 404."""
        task_id = create_task(client).json()["id"]
        assert client.delete(f"/api/tasks/{task_id}").status_code == 200
        assert client.delete(f"/api/tasks/{task_id}").status_code == 404
