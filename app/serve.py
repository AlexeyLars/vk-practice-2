import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import UUID

from store import NAMES, VEHICLES, ROOT, cache, connect, key, probability


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/health':
            return self.reply(200, {'ready': True})
        parts = self.path.strip('/').split('/')
        if len(parts) != 3 or parts[0] != 'predict' or parts[2] not in VEHICLES:
            return self.reply(404, {'error': 'uknnown route or vehicle'})
        try:
            run = str(UUID(parts[1]))
        except ValueError:
            return self.reply(400, {'error': 'invalid run id'})
        vehicle = parts[2]
        stored, model = cache.mget(key(run, vehicle), key(run, 'model'))
        if not stored or not model:
            return self.reply(404, {'error': 'model or features unvailable'})
        features = json.loads(stored)
        score = probability(json.loads(model), [features[k] for k in NAMES])
        self.reply(200, dict(vehicle=vehicle, features=features, probability=score))


if __name__ == '__main__':
    with connect() as conn:
        conn.execute((ROOT / 'schema.sql').read_text())
    ThreadingHTTPServer(('0.0.0.0', 8000), Handler).serve_forever()
