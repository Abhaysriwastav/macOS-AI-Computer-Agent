from computer_agent.persistence.database import SQLiteTaskStore
from computer_agent.persistence.repositories import TaskRepository, EventRepository, MemoryRepository


def test_sqlite_store_creates_schema() -> None:
    store = SQLiteTaskStore(path=':memory:')
    tables = store.list_tables()
    assert 'tasks' in tables
    assert 'task_steps' in tables
    assert 'events' in tables
    assert 'memories' in tables
    assert 'checkpoints' in tables
    assert 'permissions' in tables


def test_repositories_can_write_and_read() -> None:
    store = SQLiteTaskStore(path=':memory:')
    task_repo = TaskRepository(store)
    event_repo = EventRepository(store)
    memory_repo = MemoryRepository(store)

    task_id = task_repo.create_task('demo', 'important')
    event_repo.log_event(task_id, 'started', {'source': 'ui'})
    memory_repo.add_memory('context', 'user asked to open Downloads')

    task = task_repo.get_task(task_id)
    events = event_repo.get_events(task_id)
    memories = memory_repo.list_memories()

    assert task['title'] == 'demo'
    assert events[0]['event_type'] == 'started'
    assert memories[0]['content'] == 'user asked to open Downloads'
