from pathlib import Path

from src.agent.sandbox import AgentSandbox


def test_sandbox_resolves_relative_base_path_before_child_creation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    sandbox = AgentSandbox("relative-root")
    child = sandbox.create("agent-1")

    assert sandbox.base_path == (tmp_path / "relative-root").resolve()
    assert child == sandbox.base_path / "agent-1"
    assert child.exists()


def test_sandbox_resolves_symlinked_base_path_before_child_creation(tmp_path):
    real_root = tmp_path / "real-root"
    real_root.mkdir()
    linked_root = tmp_path / "linked-root"
    linked_root.symlink_to(real_root, target_is_directory=True)

    sandbox = AgentSandbox(str(linked_root))
    child = sandbox.create("agent-2")

    assert sandbox.base_path == real_root.resolve()
    assert child == real_root.resolve() / "agent-2"
    assert child.exists()


def test_sandbox_default_base_path_is_absolute_and_resolved():
    sandbox = AgentSandbox()

    assert sandbox.base_path.is_absolute()
    assert sandbox.base_path == Path(sandbox.base_path).resolve()
