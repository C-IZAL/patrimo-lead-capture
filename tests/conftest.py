from __future__ import annotations

from pathlib import Path

import pytest

from lead_capture_engine import ConfigTenant, charger_config


@pytest.fixture(scope="session")
def chemin_cabinet_cgp() -> Path:
    return Path(__file__).resolve().parent.parent / "tenants" / "cabinet-cgp.yaml"


@pytest.fixture(scope="session")
def config_cabinet_cgp(chemin_cabinet_cgp: Path) -> ConfigTenant:
    return charger_config(chemin_cabinet_cgp)
