import os

os.environ.setdefault("MUJOCO_GL", "egl")


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: full scripted episode (~1-2 min on CPU)")
