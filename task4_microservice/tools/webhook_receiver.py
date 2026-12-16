"""A tiny server that prints every webhook it receives. For demos only.

Run:  python tools/webhook_receiver.py
Then start the API with WEBHOOK_URL pointing at http://127.0.0.1:9000/hook
"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        print("WEBHOOK RECEIVED:", json.dumps(json.loads(body), indent=2), flush=True)
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):  # hide the default access log
        pass


if __name__ == "__main__":
    print("Listening on http://0.0.0.0:9000 ... press Ctrl+C to stop", flush=True)
    HTTPServer(("0.0.0.0", 9000), Receiver).serve_forever()