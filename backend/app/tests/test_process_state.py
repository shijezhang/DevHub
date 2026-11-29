from __future__ import annotations

import os

import psutil

from app.services.process_tree import ProcessState, inspect_process


def test_inspect_process_classifies_identity_and_absence():
    create_time = psutil.Process(os.getpid()).create_time()

    assert inspect_process(os.getpid(), create_time) is ProcessState.ALIVE
    assert (
        inspect_process(os.getpid(), create_time - 30.0)
        is ProcessState.IDENTITY_CHANGED
    )
    assert inspect_process(999_999_999, None) is ProcessState.GONE
    assert inspect_process(None, None) is ProcessState.GONE


def test_inspect_process_reports_access_denied(monkeypatch):
    def denied(self):
        raise psutil.AccessDenied(pid=self.pid)

    monkeypatch.setattr(psutil.Process, "create_time", denied)
    assert inspect_process(os.getpid(), 1.0) is ProcessState.ACCESS_DENIED
