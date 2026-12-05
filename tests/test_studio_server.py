"""The studio's server holds the burst of requests a page makes (a page asks for every script at once)."""
import http.client
import threading

from worldgod import studio


def test_the_server_queues_a_burst_of_connections_instead_of_refusing_them():
    assert studio.StudioServer.request_queue_size >= 128  # the stock 5 overflows: ERR_CONNECTION_REFUSED / reset in the browser
    server = studio.StudioServer(("127.0.0.1", 0), studio.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    scripts = sorted(p.name for p in studio.PLAYER_DIR.glob("*.js"))
    failures, lock = [], threading.Lock()
    burst = 200

    def get(barrier, name):
        try:
            barrier.wait()
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
            connection.request("GET", f"/play/{name}")
            answer = connection.getresponse()
            answer.read()
            connection.close()
            assert answer.status == 200
        except Exception as error:  # noqa: BLE001  a refusal, a reset or a bad answer all count
            with lock:
                failures.append(repr(error)[:100])

    try:
        for _ in range(4):
            barrier = threading.Barrier(burst)
            threads = [threading.Thread(target=get, args=(barrier, scripts[i % len(scripts)])) for i in range(burst)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
    finally:
        server.shutdown()
        server.server_close()
    assert failures == []
