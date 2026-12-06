"""Изолированные тесты: реальная машина не участвует в прогонах.

Кандидаты путей zapret из ``core/paths.py`` (``C:\\zapret-...``,
``D:\\zapret-...``) существуют на машине разработчика и раньше делали
падающим ``test_cmdparser_layout`` - тогда как CI на чистой машине был
зелёным. Тесты должны быть герметичны: кандидаты пусты, всё, что нужно,
создаётся во ``tmp_path``.

Ручные живые прогоны (``tests/manual/*.py``) запускаются как скрипты и
conftest не загружают - они работают с реальной машиной намеренно.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import paths  # noqa: E402


@pytest.fixture(autouse=True)
def _no_real_install_dirs(monkeypatch):
    monkeypatch.setattr(paths, "_CANDIDATE_DIRS", ())
