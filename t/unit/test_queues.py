from threading import Event, Thread

import pytest

from billiard import JoinableQueue, Queue


class test_closed_queue:

    @pytest.mark.parametrize('queue_type', [Queue, JoinableQueue])
    def test_put_raises_value_error(self, queue_type):
        # put() only asserted this, so under python -O the item was
        # accepted and then lost by the feeder thread.
        q = queue_type()
        q.close()
        with pytest.raises(ValueError, match='is closed'):
            q.put(1)
        with pytest.raises(ValueError, match='is closed'):
            q.put_nowait(1)

    @pytest.mark.parametrize('queue_type', [Queue, JoinableQueue])
    def test_get_raises_value_error(self, queue_type):
        q = queue_type()
        q.close()
        with pytest.raises(ValueError, match='is closed'):
            q.get()
        with pytest.raises(ValueError, match='is closed'):
            q.get(timeout=0.1)
        with pytest.raises(ValueError, match='is closed'):
            q.get_nowait()

    @pytest.mark.parametrize('queue_type', [Queue, JoinableQueue])
    def test_join_thread_requires_closed_queue(self, queue_type):
        q = queue_type()
        with pytest.raises(ValueError, match='not closed'):
            q.join_thread()
        q.close()
        q.join_thread()


class test_queue_pickling_errors:

    @pytest.mark.parametrize('queue_type', [Queue, JoinableQueue])
    def test_failed_pickling_releases_capacity_and_feeder_recovers(self, queue_type):
        class Unpicklable:
            def __reduce__(self):
                raise TypeError('cannot pickle this item')

        queue = queue_type(1)
        try:
            queue.put(Unpicklable())
            queue.put('next item', timeout=5)
            assert queue.get(timeout=5) == 'next item'

            if queue_type is JoinableQueue:
                queue.task_done()
                finished = Event()

                def join():
                    queue.join()
                    finished.set()

                Thread(target=join, daemon=True).start()
                assert finished.wait(5)
        finally:
            queue.close()
            queue.join_thread()
