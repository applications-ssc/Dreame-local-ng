"""Tests der Zeichen-Logik des Karteneditors (JS aus web.py, per Node ausgefuehrt)."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "dreame_local" / "app" / "web.py"


def _zd_js() -> str:
    src = WEB.read_text(encoding="utf-8")
    m = re.search(r"/\*ZD-BEGIN\*/.*?/\*ZD-END\*/", src, re.S)
    assert m, "ZD-Block fehlt in web.py"
    return m.group(0)


HARNESS = r"""
%s
function mk(){
  const list=[];let edit=null;
  const env={minLen:2,
    create(kind,a,b){list.push({kind,a:a.slice(),b:b.slice()});return list.length-1},
    move(r,a,b){list[r].a=a.slice();list[r].b=b.slice()},
    drop(r){list.splice(r,1);if(edit===r)edit=null},
    edit(r){edit=r},changed(){},
    defaultEnd(k,a){return zdDefaultEnd(k,a,20,200,200)}};
  const c=zdCreate(env);
  return {c,list,get edit(){return edit}};
}
const out={};
const S=(x,y)=>[x,y];
// 1) Ziehen: Rechteck von A nach B, Editiermodus auf dem Element
{const t=mk();t.c.setTool('nogo');
 t.c.down(S(10,10),S(10,10),0);t.c.move(S(30,30),S(30,30));t.c.move(S(50,40),S(50,40));t.c.up(S(50,40),S(50,40),100);
 out.drag={list:t.list,edit:t.edit,phase:t.c.state.phase}}
// 2) Klick: Standardgroesse, zweiter Klick setzt Endpunkt
{const t=mk();t.c.setTool('nomop');
 t.c.down(S(10,10),S(10,10),0);t.c.up(S(10,10),S(10,10),50);
 out.click1={list:t.list.map(e=>({...e})),phase:t.c.state.phase,edit:t.edit};
 t.c.move(S(60,70),S(60,70));
 t.c.down(S(60,70),S(60,70),1000);t.c.up(S(60,70),S(60,70),1050);
 out.click2={list:t.list,phase:t.c.state.phase,edit:t.edit}}
// 3) Wand: Polyline per Klick, Doppelklick beendet, Rest wird verworfen
{const t=mk();t.c.setTool('wall');
 t.c.down(S(10,10),S(10,10),0);t.c.up(S(10,10),S(10,10),50);
 t.c.down(S(50,10),S(50,10),1000);t.c.up(S(50,10),S(50,10),1050);
 t.c.down(S(50,60),S(50,60),2000);t.c.up(S(50,60),S(50,60),2050);
 out.polyBefore=t.list.length;
 t.c.down(S(50,60),S(50,60),2200);t.c.up(S(50,60),S(50,60),2250);
 out.poly={list:t.list,phase:t.c.state.phase,edit:t.edit}}
// 4) Wand: Editiermodus verlassen verwirft das unfertige Segment
{const t=mk();t.c.setTool('wall');
 t.c.down(S(10,10),S(10,10),0);t.c.up(S(10,10),S(10,10),50);
 t.c.down(S(50,10),S(50,10),1000);t.c.up(S(50,10),S(50,10),1050);
 t.c.setTool(null);
 out.leave={list:t.list,phase:t.c.state.phase}}
// 5) Wand ziehen setzt die Kette fort
{const t=mk();t.c.setTool('wall');
 t.c.down(S(10,10),S(10,10),0);t.c.move(S(40,10),S(40,10));t.c.up(S(40,10),S(40,10),80);
 out.wdrag={n:t.list.length,first:t.list[0],pending:t.list[1],phase:t.c.state.phase}}
// 6) Zweiter Finger bricht Ziehen ab, Rechteck mit Standardgroesse bleibt beim Verlassen
{const t=mk();t.c.setTool('clean');
 t.c.down(S(10,10),S(10,10),0);t.c.move(S(40,40),S(40,40));t.c.abort();
 out.abort={n:t.list.length,phase:t.c.state.phase};
 t.c.down(S(10,10),S(10,10),500);t.c.up(S(10,10),S(10,10),520);t.c.setTool(null);
 out.keep={n:t.list.length}}
// 7) Kleine Bewegung unter Schwelle bleibt Klick
{const t=mk();t.c.setTool('nogo');
 t.c.down(S(10,10),S(10,10),0);t.c.move(S(12,11),S(12,11));t.c.up(S(12,11),S(12,11),40);
 out.tiny={n:t.list.length,phase:t.c.state.phase,end:t.list[0].b}}
// 8) Rechtsklick/Escape: nur offenes Wandsegment weg, fertige bleiben; Flaeche unberuehrt
{const t=mk();t.c.setTool('wall');
 t.c.down(S(10,10),S(10,10),0);t.c.up(S(10,10),S(10,10),50);
 t.c.down(S(50,10),S(50,10),1000);t.c.up(S(50,10),S(50,10),1050);
 const r1=t.c.cancelPending();
 out.cp={r1,n:t.list.length,phase:t.c.state.phase,edit:t.edit,r2:t.c.cancelPending()};
 const u=mk();u.c.setTool('nogo');u.c.down(S(10,10),S(10,10),0);u.c.up(S(10,10),S(10,10),50);
 out.cpRect={r:u.c.cancelPending(),n:u.list.length}}
// Griffe
out.handles=zdHandles([1,2,5,8],true).map(h=>h.id+':'+h.x+','+h.y);
out.hw=zdHandles([1,2,5,8],false).length;
out.mv=[zdMoveHandle([1,2,5,8],'c3',9,9),zdMoveHandle([1,2,5,8],'c4',9,9),zdMoveHandle([1,2,5,8],'p1',0,0)];
out.defEdge=[zdDefaultEnd('nogo',[190,190],20,200,200),zdDefaultEnd('wall',[190,10],20,200,200)];
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "Node fehlt")
class ZoneDrawTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "-e", HARNESS % _zd_js()], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr
        cls.o = json.loads(r.stdout)

    def test_drag_creates_rect(self):
        o = self.o["drag"]
        self.assertEqual(o["list"], [{"kind": "nogo", "a": [10, 10], "b": [50, 40]}])
        self.assertEqual((o["edit"], o["phase"]), (0, "idle"))

    def test_click_default_size_then_second_click_sets_end(self):
        c1 = self.o["click1"]
        self.assertEqual(c1["list"], [{"kind": "nomop", "a": [10, 10], "b": [30, 30]}])
        self.assertEqual((c1["phase"], c1["edit"]), ("armed", 0))
        c2 = self.o["click2"]
        self.assertEqual(c2["list"], [{"kind": "nomop", "a": [10, 10], "b": [60, 70]}])
        self.assertEqual(c2["phase"], "idle")

    def test_wall_polyline_double_click_ends(self):
        self.assertEqual(self.o["polyBefore"], 3)  # 2 fertige Segmente + offenes
        p = self.o["poly"]
        self.assertEqual([(e["a"], e["b"]) for e in p["list"]],
                         [([10, 10], [50, 10]), ([50, 10], [50, 60])])
        self.assertEqual((p["phase"], p["edit"]), ("idle", 1))

    def test_leaving_drops_unfinished_wall(self):
        self.assertEqual(len(self.o["leave"]["list"]), 1)
        self.assertEqual(self.o["leave"]["phase"], "idle")

    def test_wall_drag_continues_chain(self):
        w = self.o["wdrag"]
        self.assertEqual(w["n"], 2)
        self.assertEqual((w["first"]["a"], w["first"]["b"]), ([10, 10], [40, 10]))
        self.assertEqual(w["pending"]["a"], [40, 10])
        self.assertEqual(w["phase"], "armed")

    def test_abort_and_keep_area(self):
        self.assertEqual(self.o["abort"], {"n": 0, "phase": "idle"})
        self.assertEqual(self.o["keep"]["n"], 1)

    def test_tiny_move_is_click(self):
        t = self.o["tiny"]
        self.assertEqual((t["n"], t["phase"], t["end"]), (1, "armed", [30, 30]))

    def test_cancel_pending_keeps_finished_segments(self):
        c = self.o["cp"]
        self.assertEqual((c["r1"], c["n"], c["phase"], c["edit"], c["r2"]), (True, 1, "idle", 0, False))
        self.assertEqual(self.o["cpRect"], {"r": False, "n": 1})

    def test_handles(self):
        self.assertEqual(self.o["handles"], ["p1:1,2", "p2:5,8", "c3:1,8", "c4:5,2"])
        self.assertEqual(self.o["hw"], 2)
        self.assertEqual(self.o["mv"], [[9, 2, 5, 9], [1, 9, 9, 8], [0, 0, 5, 8]])
        self.assertEqual(self.o["defEdge"], [[170, 170], [170, 10]])


class ZoneCleanDialogTests(unittest.TestCase):
    def test_dialog_uses_existing_helpers(self):
        # settings() gibt es seit 0.11.0 nicht mehr; der Aufruf brach den Klick ab
        src = (Path(__file__).resolve().parents[1] / "dreame_local" / "app" / "web.py").read_text(encoding="utf-8")
        self.assertNotIn("settings()", src)
        handler = src.split("$('zoneClean').onclick", 1)[1].split("\n};", 1)[0]
        self.assertIn("lbl('suction',robotState.suction)", handler)


if __name__ == "__main__":
    unittest.main()
