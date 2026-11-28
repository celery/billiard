import os
import signal
import time
from unittest.mock import patch

import psutil
import pytest

from billiard import forkserver, get_context

from t import skip


@skip.if_win32()
class test_forkserver:

    def test_dead_forkserver_is_replaced(self):
        dead_pid = kill_forkserver()

        assert forkserver_pid() != dead_pid

    def test_replacing_dead_forkserver_is_retried_after_failing(self):
        dead_pid = kill_forkserver()
        with patch('billiard.forkserver.spawnv_passfds',
                   side_effect=OSError('cannot start')):
            with pytest.raises(OSError, match='cannot start'):
                forkserver.ensure_running()

        assert forkserver_pid() != dead_pid

    def test_process_started_by_forkserver_keeps_using_it(self):
        own_parent, childs_parent = run_in_process(
            get_context('forkserver'), put_own_and_childs_parent_pid)

        assert childs_parent == own_parent

    def test_forked_process_keeps_using_its_parents_forkserver(self):
        server_pid = forkserver_pid()

        assert run_in_process(
            get_context('fork'), put_forkserver_pid) == server_pid


def forkserver_pid():
    """The fork server is the parent of the processes it starts."""
    return run_in_process(get_context('forkserver'), put_parent_pid)


def kill_forkserver():
    pid = forkserver_pid()
    os.kill(pid, signal.SIGKILL)
    # Not waited for with waitpid(): billiard has to find it dead itself.
    process = psutil.Process(pid)
    deadline = time.monotonic() + 10
    while process.status() != psutil.STATUS_ZOMBIE:
        assert time.monotonic() < deadline, 'fork server is still running'
        time.sleep(0.01)
    return pid


def run_in_process(ctx, target):
    """Return what *target* puts on its queue from a new process."""
    queue = ctx.SimpleQueue()
    process = ctx.Process(target=target, args=(queue,))
    process.start()
    process.join(timeout=60)
    assert process.exitcode == 0
    return queue.get()


def put_parent_pid(queue):
    queue.put(os.getppid())


def put_forkserver_pid(queue):
    queue.put(forkserver_pid())


def put_own_and_childs_parent_pid(queue):
    queue.put((os.getppid(), forkserver_pid()))
