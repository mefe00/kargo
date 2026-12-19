#!/usr/bin/env python3
# Copyright 2026 Mehmet Efe Öten
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Read-only localhost viewer for sim_autonomy.sh, forwarded over SSH."""

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import re
import time

from PIL import Image
import yaml

ROOT = Path.home() / '.local/share/kargo/runs'
PAGE = """<!doctype html><html lang="tr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kargo · Kampüs</title>
<style>
body{background:#101b29;color:white;font:17px system-ui;
max-width:1050px;margin:5vh auto;padding:1em}
h1{font-size:26px}canvas{width:100%;border-radius:12px}#state{color:#7affe0}
small{color:#bcd0df}b{color:#48cbea}
</style>
<h1>Kargo / Kampüs simülasyonu</h1>
<p id="state">Veri bekleniyor…</p>
<p id="model"></p><canvas width="1120" height="650"></canvas>
<p><b>●</b> AMCL konumu ve izlenen rota · 🟠 dropoff_a</p>
<small id="info"></small>
<script>
const c=document.querySelector('canvas'), g=c.getContext('2d');
async function refresh(){
 try {
 const d=await (await fetch('/data',{cache:'no-store'})).json();
 document.querySelector('#state').textContent=d.status;
 document.querySelector('#model').textContent=d.model||'';
 if(!d.image){g.clearRect(0,0,c.width,c.height);document.querySelector('#info').textContent='';return}
 const img=new Image();img.src='data:image/png;base64,'+d.image;await img.decode();
 c.width=img.width*2;c.height=img.height*2;
 g.imageSmoothingEnabled=false;g.drawImage(img,0,0,c.width,c.height);
 const X=x=>2*(x-d.x)/d.r,Y=y=>c.height-2*(y-d.y)/d.r;
 function dot(x,y,color){g.beginPath();g.arc(X(x),Y(y),10,0,Math.PI*2);
 g.fillStyle=color;g.fill();g.lineWidth=2;g.strokeStyle='#162231';g.stroke()}
 dot(12,4,'orange');
 g.beginPath();for(const [x,y] of d.points)g.lineTo(X(x),Y(y));
 g.strokeStyle='#007c9e';g.lineWidth=5;g.stroke();
 if(d.points.length)dot(...d.points.at(-1),'#48cbea');
 document.querySelector('#info').textContent=d.info;
 }catch{document.querySelector('#state').textContent='Bağlantı kesildi'}
 finally{setTimeout(refresh,1000)}
}
refresh()
</script></html>"""


def snapshot() -> dict:
    run = Path((ROOT / 'latest-path').read_text().strip()).resolve()
    if run.parent != ROOT.resolve() or not run.name.startswith('campus.'):
        raise ValueError('Unexpected trial directory')
    folder = run / 'sites/sim_campus/maps'
    meta = yaml.safe_load((folder / 'main.yaml').read_text())
    buf = io.BytesIO()
    with Image.open(folder / 'main.pgm') as image:
        image.save(buf, format='PNG')
    log = run / 'launch.log'
    lines = log.read_text(errors='replace').splitlines()
    samples = [s for s in lines if re.search(r'\] (TRIAL |ARRIVED |RESULT |ESTOP )', s)]
    points = [
        list(map(float, p))
        for s in samples
        for p in re.findall(r'pose=\(([-.\d]+),([-.\d]+)\)', s)
    ]
    status = 'Simülasyon · Konum bekleniyor' if not points else 'Simülasyon · Son ölçüm'
    if (run / 'success').exists():
        status = 'Tamamlandı · İstasyona ulaşıldı ve araç durdu'
    elif any('Traceback (most recent call last)' in s for s in lines):
        status = 'Hata · Görev tamamlanmadı'
    elif time.time() - log.stat().st_mtime > 15:
        status = 'Güncelleme yok · Son kayıt'
    backend = next((s.split('VISION backend ')[1] for s in lines if 'VISION backend ' in s), '')
    zone = next((s for s in reversed(lines) if 'VISION zone ' in s), '')
    if zone:
        backend += ' · ' + (
            'Son öneri %50 hız sınırı' if 'zone True' in zone else 'Ek hız sınırı yok'
        )
    return {
        'model': backend,
        'status': status,
        'points': points,
        'x': meta['origin'][0],
        'y': meta['origin'][1],
        'r': meta['resolution'],
        'image': base64.b64encode(buf.getvalue()).decode(),
        'info': run.name + ' · ' + (samples[-1].split('] ', 1)[-1] if samples else ''),
    }


class Viewer(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == '/':
            data, mime = PAGE.encode(), 'text/html'
        elif self.path == '/data':
            try:
                payload = snapshot()
            except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError):
                payload = {'status': 'Simülasyon verisi bekleniyor…'}
            data, mime = json.dumps(payload).encode(), 'application/json'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args: object) -> None:
        pass


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1', 18765), Viewer) as server:
        print('http://127.0.0.1:18765', flush=True)
        server.serve_forever()
