"""MQTT-Discovery fuer Home Assistant (ohne Broker, mit nachgestelltem Client)."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import ha
from device import HA_STATE, Device

# HA 2026.12, components/mqtt/vacuum.py: STRING_TO_SERVICE bzw. POSSIBLE_STATES
HA_FEATURES = {"start", "stop", "pause", "return_home", "fan_speed", "locate", "clean_spot", "send_command"}
HA_STATES = {"idle", "docked", "error", "paused", "returning", "cleaning"}


class HaDiscoveryBase(unittest.TestCase):
    def bridge(self, did="123"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        dev = Device(did, "u", "dreame.vacuum.r2469a", "eu", publish=None, upload_base="", data_dir=Path(tmp.name))
        patcher = mock.patch.object(ha.mqtt, "Client")
        self.client_cls = patcher.start()
        self.addCleanup(patcher.stop)
        return ha.HaBridge(dev, {"mqtt_host": "localhost"})

    def published(self):
        return {c.args[0]: c.args[1] for c in self.client_cls.return_value.publish.call_args_list}


class VacuumEntityTests(HaDiscoveryBase):
    def test_config_and_state_match_ha_schema(self):
        br = self.bridge()
        br.start()
        br._on_connect(br.client, None, None, 0)
        pub = self.published()
        cfg = json.loads(pub["homeassistant/vacuum/dreame_local_123_vacuum/config"])
        self.assertLessEqual(set(cfg["supported_features"]), HA_FEATURES)
        self.assertFalse([k for k in cfg if k.startswith("battery")])
        self.assertIn(json.loads(pub[cfg["state_topic"]])["state"], HA_STATES)
        # Der Akkustand bleibt als eigener Sensor erhalten
        self.assertIn("homeassistant/sensor/dreame_local_123_battery/config", pub)

    def test_all_states_known_to_ha(self):
        self.assertLessEqual(set(HA_STATE.values()), HA_STATES)


if __name__ == "__main__":
    unittest.main()
