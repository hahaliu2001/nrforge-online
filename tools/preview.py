"""The site of docs/ on this computer, at the same path as at GitHub: python3 tools/preview.py [PORT]"""
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = '/nrforge-online'


class Site(SimpleHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == '/':
            self.send_response(302)
            self.send_header('Location', f'{BASE}/')
            self.end_headers()
        elif self.path.startswith(f'{BASE}/'):
            self.path = self.path[len(BASE):]
            super().do_GET()
        else:
            self.send_error(404)

    def end_headers(self) -> None:
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, *args) -> None:
        pass


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8790
    server = ThreadingHTTPServer(('127.0.0.1', port), partial(Site, directory=str(Path(__file__).parent.parent / 'docs')))
    print(f'http://127.0.0.1:{port}{BASE}/   (Ctrl-C ends it)', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
