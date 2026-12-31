"""Eigene Kartenframes des Roboters (Slot 0/1) gehen unveraendert an die Integration (synthetische Daten)."""
import asyncio
import json
import os
import time
from unittest import mock

from test_map_layer import Base, frame, write_list

import frames
import mapstore
from mapblob import MapFrame
from mapview import to_frame_map


def status(value):
    params = [{"siid": 6, "piid": 1, "value": value}]
    return json.dumps({"data": {"method": "properties_changed", "params": params}}).encode()


class RobotMapTests(Base):
    """Karte 15 ist gespeichert; der Roboter nummeriert seine Live-Frames mit 1."""

    def setUp(self):
        super().setUp()
        self.relay = frames.FrameRelay(self.dev)
        self.now = time.time()
        write_list(self.root, [15], curr=15, mtime=self.now - 100)

    def robot_file(self, slot="0", age=0, map_id=1, frame_id=8, kind="I", **info):
        info = {"ris": 2, "fsm": 1, "curid": "15", "rism": frame(15), "tr": "S1,1", **info}
        text = frame(map_id, kind, info=info, frame_id=frame_id)
        (self.root / slot).write_text(text)
        os.utime(self.root / slot, (self.now - age, self.now - age))
        return text

    def answer(self, live=None):
        self.dev.props["6.1"] = live
        return asyncio.run(frames.live_map_blob(self.dev))

    def forward(self, value):
        self.dev.props["6.1"] = value
        payload = status(value)
        out = asyncio.run(self.relay.transform(payload))
        return None if out is payload else MapFrame.parse(json.loads(out)["data"]["params"][0]["value"])

    def test_answer_and_p_frames_belong_together(self):
        text = self.robot_file()
        self.assertEqual(self.answer(frame(1, "P", frame_id=9)), text)
        self.assertIsNone(self.forward(frame(1, "P", frame_id=9, info={"tr": "L1,1"})))
        self.assertEqual(self.dev.map_path, "L1,1")  # Spur der Web-UI wird weiter gesammelt

    def test_newest_slot_counts(self):
        self.robot_file("0", age=5)
        text = self.robot_file("1", age=1, frame_id=9)
        self.assertEqual(self.answer(), text)

    def test_p_frame_of_a_new_run_makes_the_integration_ask_again(self):
        self.robot_file(map_id=1)
        self.assertEqual(self.forward(frame(4, "P")).map_id, 15)

    def test_complete_i_frame_is_forwarded_unchanged(self):
        info = {"ris": 2, "fsm": 1, "curid": "15", "rism": frame(15)}
        self.assertIsNone(self.forward(frame(1, info=info)))
        self.assertEqual(self.forward(frame(1, info={})).map_id, 15)

    def test_frames_without_rooms_are_still_replaced(self):
        for change in ({"ris": 1}, {"rism": None}, {"rism": "kaputt"}, {"rism": frame(7)}, {"curid": "x"}, {"kind": "P"}):
            with self.subTest(change):
                self.robot_file(**change)
                self.assertEqual(MapFrame.parse(self.answer(frame(1, "P"))).map_id, 15)
                self.assertEqual(self.forward(frame(1, "P")).map_id, 15)

    def test_other_floor_only_while_the_robot_is_on_it(self):
        text = self.robot_file(map_id=4, curid="42", ris=1, rism=None)
        self.assertEqual(self.answer(frame(4, "P")), text)
        self.assertIsNone(self.forward(frame(4, "P")))
        self.assertIsNone(self.forward(frame(4, info={"curid": "42", "ris": 1})))
        for live in (None, frame(1, "P")):
            self.assertEqual(MapFrame.parse(self.answer(live)).map_id, 15)

    def test_later_edit_of_the_saved_map(self):
        self.robot_file()
        self.assertIsNone(self.forward(frame(1, "P", frame_id=9)))
        renamed = frame(15, info={"seg_inf": {"1": {"name": "neu"}}})
        (self.root / "9").write_text(json.dumps({"curr_id": 15, "mapstr": [{"map": renamed}]}))
        os.utime(self.root / "9", (self.now + 5, self.now + 5))
        # ein P-Frame mit anderer ID loest die neue Anfrage aus, danach geht es normal weiter
        self.assertEqual(self.forward(frame(1, "P", frame_id=10)).map_id, 15)
        self.assertIsNone(self.forward(frame(1, "P", frame_id=11)))
        out = MapFrame.parse(self.answer(frame(1, "P")))
        self.assertEqual((out.map_id, out.info["rism"], out.info["tr"]), (1, renamed, "S1,1"))

    def test_later_split_of_a_room_invalidates_the_pixels(self):
        self.robot_file()
        (self.root / "9").write_text(json.dumps({"curr_id": 15, "mapstr": [{"map": frame(15, w=5)}]}))
        os.utime(self.root / "9", (self.now + 5, self.now + 5))
        self.assertEqual(MapFrame.parse(self.answer(frame(1, "P"))).map_id, 15)

    def test_file_is_read_once(self):
        self.robot_file()
        read = mapstore.MapStore._read_robot
        with mock.patch.object(mapstore.MapStore, "_read_robot", side_effect=read) as calls:
            for i in range(3):
                self.forward(frame(1, "P", frame_id=i))
        self.assertEqual(calls.call_count, 1)


class FrameMapTests(Base):
    def test_rooms_above_six_stay_rooms(self):
        self.assertEqual(to_frame_map(bytes([0, 1, 6, 7, 20, 60])), bytes([0, 4, 24, 28, 80, 240]))
        self.assertEqual(to_frame_map(bytes([61, 63, 252, 249, 255])), bytes([252, 252, 244, 248, 252]))
