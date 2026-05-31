from unittest.mock import Mock, patch

from fastapi import BackgroundTasks


def test_enqueue_document_processing_uses_fastapi_background_tasks_in_local_mode(monkeypatch):
    from app.core.config import settings
    from app.core.tasks import enqueue_document_processing, run_local_document_processing

    monkeypatch.setattr(settings, "cloud_tasks_worker_url", "")
    background_tasks = BackgroundTasks()

    dispatch_id = enqueue_document_processing(
        "user-test-001",
        "doc-test-001",
        background_tasks=background_tasks,
    )

    assert dispatch_id == "local-background:doc-test-001"
    assert len(background_tasks.tasks) == 1
    task = background_tasks.tasks[0]
    assert task.func is run_local_document_processing
    assert task.args == ("user-test-001", "doc-test-001")


def test_enqueue_document_processing_uses_asyncio_task_without_background_tasks(monkeypatch):
    from app.core.config import settings
    from app.core.tasks import enqueue_document_processing

    monkeypatch.setattr(settings, "cloud_tasks_worker_url", "")
    coroutine = Mock(name="local_processing_coroutine")
    run_local = Mock(return_value=coroutine)

    with (
        patch("app.core.tasks.run_local_document_processing", new=run_local),
        patch("app.core.tasks.asyncio.create_task") as create_task,
    ):
        dispatch_id = enqueue_document_processing("user-test-002", "doc-test-002")

    assert dispatch_id == "local-background:doc-test-002"
    run_local.assert_called_once_with("user-test-002", "doc-test-002")
    create_task.assert_called_once_with(coroutine)


def test_tasks_dispatcher_keeps_cloud_tasks_production_path():
    import inspect
    import app.core.tasks as tasks

    source = inspect.getsource(tasks.enqueue_document_processing)

    assert "tasks_v2.CloudTasksClient" in source
    assert "/api/v1/worker/process-document" in source
    assert "oidc_token" in source
