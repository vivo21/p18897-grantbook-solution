"""pytest 会话编排：整场只建一次库、跑一次迁移、起停服务（各用例自备数据）。"""
import pytest

import harness as H


@pytest.fixture(scope="session", autouse=True)
def _grantbook_env():
    H.setup()
    yield
    H.teardown()


def pytest_sessionfinish(session, exitstatus):
    H.teardown()
