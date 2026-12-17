"""Protocol checks for the TV client with a fake TV (no network)."""
import importlib.util
import json
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("frame_tv", ROOT / "custom_components/frame_energy/tv.py")
tv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tv)


def art(event, **data):
    return json.dumps({"event": "d2d_service_message", "data": json.dumps({"event": event, **data})})


class FakeTV:
    """Replays scripted replies and records what the client sent."""

    def __init__(self, replies, token="T1"):
        self.replies = [json.dumps({"event": "ms.channel.connect", "data": {"token": token}}),
                        json.dumps({"event": "ms.channel.ready"}), *replies]
        self.sent, self.binary, self.url, self.closed = [], [], None, False

    def __call__(self, url, **kwargs):
        self.url = url
        return self

    def settimeout(self, value):
        pass

    def recv(self):
        if not self.replies:
            raise TimeoutError("timed out")
        return self.replies.pop(0)

    def send(self, text):
        self.sent.append(json.loads(json.loads(text)["params"]["data"]))

    def send_binary(self, data):
        self.binary.append(data)

    def close(self):
        self.closed = True


class Clock:
    """A fake time.monotonic(), so the tests need no real waiting."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class ChattyTV(FakeTV):
    """After the scripted replies it keeps sending other messages, 50 s apart."""

    def __init__(self, clock, replies=()):
        super().__init__(list(replies))
        self.clock, self.reads = clock, 0

    def recv(self):
        if self.replies:
            return self.replies.pop(0)
        self.reads += 1
        self.clock.now += 50
        return art("other_event")


class FakeTimer:
    """Stands for threading.Timer: records the watchdog instead of starting a thread."""

    created = []

    def __init__(self, interval, function):
        self.interval, self.function = interval, function
        self.started = self.cancelled = False
        self.daemon = False
        FakeTimer.created.append(self)

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def fire(self):
        """What the real timer does when the total time is over."""
        self.function()


class HangingTV(FakeTV):
    """Opens the channel, then a read never ends on its own (pings keep it alive).

    The only way out is the watchdog closing the socket from outside.
    """

    def __init__(self, replies=()):
        super().__init__(list(replies))
        self.aborted = False

    def abort(self):
        self.aborted = True

    def recv(self):
        if self.replies:
            return self.replies.pop(0)
        FakeTimer.created[-1].fire()  # the total time runs out during this read
        if self.aborted or self.closed:
            raise ConnectionError("socket is already closed")
        raise AssertionError("the read should have been ended by the watchdog")


class UploaderTests(unittest.TestCase):
    def setUp(self):
        FakeTimer.created.clear()
        patcher = mock.patch.object(tv.FrameClient, "timer_factory", FakeTimer)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_watchdog_ends_a_read_that_never_returns(self):
        fake = HangingTV()
        with self.assertRaises(tv.FrameError):
            tv.publish("10.0.0.5", "T0", b"JPEG", [], connector=fake)
        self.assertTrue(fake.aborted)
        self.assertTrue(fake.closed)
        timer = FakeTimer.created[-1]
        self.assertAlmostEqual(timer.interval, tv.TOTAL_TIMEOUT, delta=1)
        self.assertTrue(timer.daemon)

    def test_watchdog_ends_a_stuck_handshake_with_a_clear_message(self):
        fake = HangingTV()
        fake.replies = [json.dumps({"event": "ms.channel.connect", "data": {}})]  # never "ready"
        with self.assertRaises(tv.FrameError) as caught:
            tv.pair("10.0.0.5", connector=fake)
        self.assertIn("too long", str(caught.exception))
        self.assertIn("Allow", str(caught.exception))
        self.assertTrue(FakeTimer.created[-1].cancelled)
        self.assertTrue(fake.closed)

    def test_silent_tv_gets_a_new_connection(self):
        silent, answering = HangingTV(), FakeTV([art("image_added", content_id="MY_F0012"),
                                                 art("artmode_status", value="on")])
        silent.replies = []  # accepts the connection, then says nothing
        calls = []

        def connector(url, **kwargs):
            calls.append(url)
            return silent if len(calls) == 1 else answering

        result = tv.publish("10.0.0.5", "T0", b"JPEG", [], connector=connector)
        self.assertEqual(result["content_id"], "MY_F0012")
        self.assertEqual(len(calls), 2)
        self.assertTrue(silent.closed)
        self.assertEqual(silent.binary, [])  # the picture is sent once, never twice
        self.assertEqual(len(answering.binary), 1)
        self.assertEqual(FakeTimer.created[0].interval, tv.HANDSHAKE_TRIES[0])
        self.assertTrue(FakeTimer.created[-1].cancelled)

    def test_error_says_what_the_tv_sent(self):
        for replies, heard in (([], "the TV sent: nothing"),
                               ([json.dumps({"event": "ms.channel.connect", "data": {}})], "the TV sent: ms.channel.connect")):
            calls = []

            def connector(url, **kwargs):
                fake = HangingTV()
                fake.replies = list(replies)
                calls.append(fake)
                return fake

            with self.assertRaises(tv.FrameError) as caught:
                tv.publish("10.0.0.5", "T0", b"JPEG", [], connector=connector)
            self.assertIn(heard, str(caught.exception))
            self.assertIn("Connected 3 times", str(caught.exception))
            self.assertEqual(len(calls), len(tv.HANDSHAKE_TRIES))
            self.assertTrue(all(fake.closed for fake in calls))

    def test_pairing_knocks_only_once(self):
        calls = []

        def connector(url, **kwargs):
            calls.append(url)
            fake = HangingTV()
            fake.replies = []
            return fake

        with self.assertRaises(tv.FrameError):
            tv.pair("10.0.0.5", connector=connector)
        self.assertEqual(len(calls), 1)  # a second try would close the "Allow" message

    def test_handshake_tries_fit_in_the_total_time(self):
        self.assertLessEqual(sum(tv.HANDSHAKE_TRIES), tv.TOTAL_TIMEOUT)

    def test_unreachable_tv_is_named(self):
        def connector(url, **kwargs):
            raise TimeoutError("timed out")

        with self.assertRaises(tv.FrameError) as caught:
            tv.publish("10.0.0.5", "T0", b"JPEG", [], connector=connector)
        self.assertIn("could not be reached at 10.0.0.5", str(caught.exception))

    def test_watchdog_is_stopped_after_a_normal_update(self):
        fake = FakeTV([art("image_added", content_id="MY_F0012"), art("artmode_status", value="on")])
        tv.publish("10.0.0.5", "T0", b"JPEG", [], connector=fake)
        timer = FakeTimer.created[-1]
        self.assertTrue(timer.started)
        self.assertTrue(timer.cancelled)

    def test_frame_layout(self):
        frame = tv.upload_frame(b"JPEG", "none")
        size = int.from_bytes(frame[:2], "big")
        header = json.loads(frame[2:2 + size])
        self.assertEqual(json.loads(header["params"]["data"])["request"], "send_image")
        self.assertEqual(frame[2 + size:], b"JPEG")

    def test_publish_uploads_shows_and_deletes_only_old_ids(self):
        fake = FakeTV([art("image_added", content_id="MY_F0012"), art("artmode_status", value="on"),
                       art("image_deleted"), art("image_deleted")])
        result = tv.publish("10.0.0.5", "T0", b"JPEG", ["MY_F0011", "MY_F0010"], connector=fake)
        self.assertEqual(result["content_id"], "MY_F0012")
        self.assertEqual(result["pending"], [])
        self.assertEqual(result["token"], "T1")
        self.assertIn("token=T0", fake.url)
        requests = [m["request"] for m in fake.sent]
        self.assertEqual(requests, ["get_artmode_status", "select_image", "delete_image_list", "delete_image_list"])
        self.assertTrue(fake.sent[1]["show"])
        deleted = [m["content_id_list"][0]["content_id"] for m in fake.sent[2:]]
        self.assertEqual(deleted, ["MY_F0011", "MY_F0010"])
        self.assertTrue(fake.closed)

    def test_live_tv_is_not_interrupted(self):
        fake = FakeTV([art("image_added", content_id="MY_F0012"), art("artmode_status", value="off"),
                       art("image_deleted")])
        result = tv.publish("10.0.0.5", "T0", b"JPEG", ["MY_F0011"], connector=fake)
        select = next(m for m in fake.sent if m["request"] == "select_image")
        self.assertEqual(select["content_id"], "MY_F0012")
        self.assertFalse(select["show"])
        self.assertEqual(result["pending"], [])

    def test_unknown_art_mode_does_not_switch(self):
        fake = FakeTV([art("image_added", content_id="MY_F0012")])
        result = tv.publish("10.0.0.5", "T0", b"JPEG", [], connector=fake)
        select = next(m for m in fake.sent if m["request"] == "select_image")
        self.assertFalse(select["show"])
        self.assertEqual(result["content_id"], "MY_F0012")

    def test_unconfirmed_upload_raises(self):
        fake = FakeTV([])
        with self.assertRaises(tv.FrameError):
            tv.publish("10.0.0.5", "T0", b"JPEG", [], connector=fake)
        self.assertTrue(fake.closed)

    def test_tv_error_raises(self):
        with self.assertRaises(tv.FrameError):
            tv.publish("10.0.0.5", "T0", b"JPEG", [], connector=FakeTV([art("error", error_code="-1")]))

    def test_failed_delete_is_kept_for_retry(self):
        fake = FakeTV([art("image_added", content_id="MY_F0012"), art("artmode_status", value="on")])
        result = tv.publish("10.0.0.5", "T0", b"JPEG", ["MY_F0011"], connector=fake)
        self.assertEqual(result["pending"], ["MY_F0011"])
        self.assertIsNotNone(result["delete_error"])

    def test_lost_connection_after_upload_keeps_all_ids(self):
        fake = FakeTV([art("image_added", content_id="MY_F0012")])

        def broken_send(text):
            raise ConnectionError("socket closed")

        fake.send = broken_send
        result = tv.publish("10.0.0.5", "T0", b"JPEG", ["MY_F0011", "MY_F0010"], connector=fake)
        self.assertEqual(result["content_id"], "MY_F0012")
        self.assertEqual(result["pending"], ["MY_F0011", "MY_F0010"])
        self.assertIn("Connection lost", result["delete_error"])
        self.assertTrue(fake.closed)

    def test_long_retry_list_is_kept_not_dropped(self):
        old = [f"MY_F{n:04d}" for n in range(1, 31)]
        replies = [art("image_added", content_id="MY_F0099"), art("artmode_status", value="on")]
        fake = FakeTV(replies + [art("image_deleted")] * tv.MAX_DELETES)
        result = tv.publish("10.0.0.5", "T0", b"JPEG", old, connector=fake)
        self.assertEqual(result["pending"], old[tv.MAX_DELETES:])
        self.assertIsNone(result["delete_error"])

    def test_refused_pairing_raises(self):
        fake = FakeTV([])
        fake.replies = [json.dumps({"event": "ms.channel.unauthorized"})]
        with self.assertRaises(tv.FrameError):
            tv.pair("10.0.0.5", connector=fake)


    def test_pairing_without_token_is_ok(self):
        fake = FakeTV([])
        fake.replies = [json.dumps({"event": "ms.channel.connect", "data": {}}), json.dumps({"event": "ms.channel.ready"})]
        self.assertEqual(tv.pair("10.0.0.5", connector=fake), "")
        self.assertNotIn("token=", fake.url)

    def test_pairing_without_ready_fails(self):
        fake = FakeTV([])
        fake.replies = [json.dumps({"event": "ms.channel.connect", "data": {}})] + [json.dumps({"event": "other"})] * 9
        with self.assertRaises(tv.FrameError):
            tv.pair("10.0.0.5", connector=fake)

    def test_total_time_limit_stops_a_chatty_tv(self):
        clock = Clock()
        fake = ChattyTV(clock)
        with mock.patch.object(tv.time, "monotonic", clock):
            with self.assertRaises(tv.FrameError) as caught:
                tv.publish("10.0.0.5", "T0", b"JPEG", [], connector=fake)
        self.assertIn("too long", str(caught.exception))
        self.assertLess(fake.reads, 5)
        self.assertTrue(fake.closed)

    def test_total_time_limit_stops_a_slow_handshake(self):
        clock = Clock()
        fake = ChattyTV(clock, replies=[json.dumps({"event": "ms.channel.connect", "data": {}})])
        fake.replies = fake.replies[2:]  # drop the scripted "ready": the TV never says it
        with mock.patch.object(tv.time, "monotonic", clock):
            with self.assertRaises(tv.FrameError):
                tv.pair("10.0.0.5", connector=fake)
        self.assertLess(fake.reads, 5)
        self.assertTrue(fake.closed)

    def test_failed_deletes_are_reported_per_id(self):
        fake = FakeTV([art("image_added", content_id="MY_F0012"), art("artmode_status", value="on"),
                       art("error", error_code="-7"), art("image_deleted")])
        result = tv.publish("10.0.0.5", "T0", b"JPEG", ["MY_F0481", "MY_F0010"], connector=fake)
        self.assertEqual(list(result["failed"]), ["MY_F0481"])
        self.assertEqual(result["pending"], ["MY_F0481"])

    def test_list_images_reads_my_photos(self):
        items = [{"content_id": "MY_F0001", "image_date": "2026:10:17 19:00:00", "width": 1920, "height": 1080}]
        fake = FakeTV([art("content_list", content_list=json.dumps(items))])
        result = tv.list_images("10.0.0.5", "T0", connector=fake)
        self.assertEqual(result["images"], items)
        self.assertEqual(fake.sent[0]["request"], "get_content_list")
        self.assertEqual(fake.sent[0]["category"], "MY-C0002")
        self.assertTrue(fake.closed)

    def test_list_images_skips_unrelated_art_events_first(self):
        items = [{"content_id": "MY_F0001", "image_date": "2026:10:17 19:00:00"}]
        fake = FakeTV([art("other_event"), art("ready_to_use"), art("content_list", content_list=json.dumps(items))])
        with self.assertLogs(tv._LOGGER.name, "WARNING") as logs:
            result = tv.list_images("10.0.0.5", "T0", connector=fake)
        self.assertEqual(result["images"], items)
        self.assertIn("MY_F0001 (2026:10:17 19:00:00)", logs.output[0])

    def test_list_images_error_names_the_events_that_arrived(self):
        fake = FakeTV([art("other_event"), art("ready_to_use")])
        with self.assertRaises(tv.FrameError) as ctx:
            tv.list_images("10.0.0.5", "T0", connector=fake)
        self.assertIn("No reply from TV", str(ctx.exception))
        self.assertIn("other_event", str(ctx.exception))
        self.assertIn("ready_to_use", str(ctx.exception))

    def test_wait_for_error_names_events_when_the_message_limit_is_hit(self):
        fake = FakeTV([art("other_event")] * 3)
        fake.recv(), fake.recv()  # skip the handshake replies
        with self.assertRaises(tv.FrameError) as ctx:
            tv.wait_for(fake, {"content_list"}, max_messages=3)
        self.assertIn("TV did not send ['content_list'] (got: ['other_event'", str(ctx.exception))

    def test_list_images_uses_the_longer_read_timeout(self):
        class RecordingTV(FakeTV):
            timeouts = []

            def settimeout(self, value):
                self.timeouts.append(value)

        fake = RecordingTV([art("content_list", content_list="[]")])
        tv.list_images("10.0.0.5", "T0", connector=fake)
        self.assertIn(60, fake.timeouts)

    def test_delete_images_logs_one_line_per_id(self):
        fake = FakeTV([art("error", error_code="-7"), art("image_deleted")])
        with self.assertLogs(tv._LOGGER.name, "WARNING") as logs:
            tv.delete_images("10.0.0.5", "T0", ["MY_F0481", "MY_F0496"], connector=fake)
        self.assertEqual(len(logs.output), 2)
        self.assertIn("TV refused to delete MY_F0481", logs.output[0])
        self.assertIn("Deleted TV picture MY_F0496", logs.output[1])

    def test_delete_images_deletes_only_named_ids_and_goes_on_after_a_refusal(self):
        fake = FakeTV([art("error", error_code="-7"), art("image_deleted")])
        result = tv.delete_images("10.0.0.5", "T0", ["MY_F0481", "MY_F0496"], connector=fake)
        self.assertEqual(result["deleted"], ["MY_F0496"])
        self.assertEqual(list(result["failed"]), ["MY_F0481"])
        named = [m["content_id_list"][0]["content_id"] for m in fake.sent]
        self.assertEqual(named, ["MY_F0481", "MY_F0496"])

    def test_confirmed_id_is_reported_at_once(self):
        class Stop(BaseException):
            """Stands for a call that never comes back."""

        fake = FakeTV([art("image_added", content_id="MY_F0012")])

        def hang(text):
            raise Stop()

        fake.send = hang
        confirmed = []
        with self.assertRaises(Stop):
            tv.publish("10.0.0.5", "T0", b"JPEG", ["MY_F0011"], connector=fake, confirmed=confirmed)
        self.assertEqual(confirmed, ["MY_F0012"])


if __name__ == "__main__":
    unittest.main()
