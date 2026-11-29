# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""Configuration of pytest for the tests of the tools."""

import pytest


def pytest_configure(config: pytest.Config) -> None:
    """Register the marker that links a test to the requirements it verifies."""
    config.addinivalue_line('markers', 'req(*identifiers): requirements verified by the test')
