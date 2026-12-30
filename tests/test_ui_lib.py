"""DOM-freie Module der Web-UI (static/js/lib) in Node, dazu die Auslieferung der Dateien."""
from pathlib import Path
import sys
import tempfile
import unittest

from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
from device import Device
from ui_source import run_module
from web import Web
import webui


class LibTests(unittest.TestCase):
    def test_robot_store_keeps_newest_answer_and_last_good_state(self):
        out = run_module("""
import {robot} from './lib/state.js';
const waiting=[],seen=[];
globalThis.fetch=()=>new Promise((ok,no)=>waiting.push({ok:s=>ok({ok:true,text:async()=>JSON.stringify(s)}),no}));
robot.subscribe((d,f)=>seen.push([d&&d.state,f]));
const slow=robot.refresh(),quick=robot.refresh();
waiting[1].ok({state:'NEU'});await quick;
waiting[0].ok({state:'ALT'});await slow;         // kommt zu spaet, zaehlt nicht
const bad=robot.refresh();waiting[2].no(new Error('weg'));await bad;
const odd=robot.refresh();waiting[3].ok({x:1});await odd;  // Antwort ohne state gilt als Fehler
const out={seen,data:robot.data.state,failed:robot.failed};
""")
        self.assertEqual(out, {"seen": [["NEU", False], ["NEU", True], ["NEU", True]], "data": "NEU", "failed": True})

    def test_api_requests_and_errors(self):
        out = run_module("""
import * as api from './lib/api.js';
const calls=[];let answer={ok:true};
globalThis.fetch=async(url,o)=>{calls.push([String(url).replace(/t=\\d+/,'T'),o.method||'GET',o.body||null]);return {ok:true,text:async()=>JSON.stringify(answer)}};
await api.getRooms('live');await api.getRobot('saved');await api.command({action:'start'});
const errors=[];
for(answer of [{ok:false,error:'Grund'},{ok:false}])for(const f of ['command','roomAction','shortcutAction'])
  await api[f]({}).catch(e=>errors.push(e.message));
const out={calls:calls.slice(0,3),errors,img:api.mapImageUrl('a b&c','saved',true),plain:api.mapImageUrl('1','live',false)};
""")
        self.assertEqual(out["calls"], [["api/rooms?T&view=live", "GET", None], ["api/robot?T&view=saved", "GET", None],
                                        ["api/command", "POST", '{"action":"start"}']])
        self.assertEqual(out["errors"], ["Grund"] * 3 + ["Befehl abgelehnt", "unbekannt", "abgelehnt"])
        self.assertEqual(out["img"], "api/map.png?v=a+b%26c&view=saved&hidden=1")
        self.assertEqual(out["plain"], "api/map.png?v=1&view=live")

    def test_room_order_and_values(self):
        out = run_module("""
import * as r from './lib/rooms.js';
import {mapToPx,pxToMap} from './lib/map.js';
const rooms=[{id:1,name:'Bad 10',attrs:{order_map:3}},{id:2,name:'bad 2',attrs:{order_map:1}},{id:3,name:'',attrs:{}}];
const by=(k,d)=>r.sortRooms(rooms,k,d,r.orderValue).map(x=>x.id);
const m={origin:[-500,200],grid:50,height:100};
const out={order:by('order',false),desc:by('order',true),name:by('name',false),ids:r.orderedIds(rooms,r.orderValue),
  ranks:[...r.orderRanks(rooms,r.orderValue)],adj:[r.adjacent([{id:1,nei:[2]},{id:2}],2,1),r.adjacent([{id:1,nei:[3]}],1,2),r.adjacent([],1,2)],
  val:['suction','times','mode','wetness'].map(k=>r.roomValue({attrs:{cleanset:[3,16,2,1,1],wetness:20}},k,{times:1})),
  back:pxToMap(m,...mapToPx(m,1000,700))};
""")
        self.assertEqual((out["order"], out["desc"], out["name"]), ([2, 1, 3], [1, 2, 3], [2, 1, 3]))
        self.assertEqual((out["ids"], out["ranks"]), ([2, 1], [[2, 1], [1, 2]]))
        self.assertEqual(out["adj"], [True, False, None])
        self.assertEqual(out["val"], [3, 1, 1, 20])
        self.assertEqual(out["back"], [1000, 700])


class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_pages_load_their_files_behind_ingress(self):
        with tempfile.TemporaryDirectory() as tmp:
            web = Web(Device("1", "u", "m", "eu", None, data_dir=Path(tmp)), data_dir=Path(tmp))
            async with TestClient(TestServer(web.app)) as client:
                for page, (path, *_) in webui.PAGES.items():
                    res = await client.get(path)
                    html = await res.text()
                    self.assertEqual((res.status, res.headers["Cache-Control"]), (200, "no-store, max-age=0"), page)
                    self.assertNotIn("@@", html)
                    self.assertNotRegex(html, r'(?:src|href)="/')
                    self.assertIn(f'src="static/js/{page}.js"', html)
                    for name in webui.scripts(page):
                        self.assertIn(f'"static/{name}"', html)
                        res = await client.get(f"/static/{name}")
                        # Module laedt der Browser nur mit JavaScript-Typ
                        self.assertEqual(res.status, 200, name)
                        self.assertIn(res.content_type, ("text/javascript", "application/javascript"), name)
                    self.assertEqual((await client.get(f"/static/css/{page}.css")).content_type, "text/css")

    async def test_static_files_are_revalidated_and_contained(self):
        with tempfile.TemporaryDirectory() as tmp:
            web = Web(Device("1", "u", "m", "eu", None, data_dir=Path(tmp)), data_dir=Path(tmp))
            async with TestClient(TestServer(web.app)) as client:
                res = await client.get("/static/js/ui.js")
                self.assertEqual(res.headers["Cache-Control"], "no-cache")
                again = await client.get("/static/js/ui.js", headers={"If-None-Match": res.headers["ETag"]})
                self.assertEqual((again.status, again.headers["Cache-Control"]), (304, "no-cache"))
                for path in ("/static/", "/static/%2e%2e/shell.html", "/static/..%2f..%2fweb.py"):
                    self.assertIn((await client.get(path)).status, (403, 404), path)


if __name__ == "__main__":
    unittest.main()
