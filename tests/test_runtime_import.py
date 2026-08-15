from __future__ import annotations


def test_runtime_imports() -> None:
    import main  # noqa: F401

    assert callable(main.build_application)
