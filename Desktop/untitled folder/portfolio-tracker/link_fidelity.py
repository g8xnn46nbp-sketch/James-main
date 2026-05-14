"""
Run this once to link your Fidelity account via Plaid.
Opens a local web page where you securely log in to Fidelity through Plaid.
"""
import http.server
import webbrowser
import threading
from dotenv import load_dotenv
from pathlib import Path

load_dotenv(Path(__file__).parent / ".env")

HTML = """<!DOCTYPE html>
<html>
<head><title>Link Fidelity</title>
<script src="https://cdn.plaid.com/link/v2/stable/link-initialize.js"></script>
</head>
<body style="font-family:sans-serif;max-width:600px;margin:80px auto;text-align:center">
<h2>Link Your Fidelity Account</h2>
<p>Click below to securely connect via Plaid.</p>
<button id="btn" style="padding:14px 28px;font-size:16px;cursor:pointer;background:#0070f3;color:white;border:none;border-radius:8px">
  Connect Fidelity
</button>
<p id="status" style="margin-top:20px;color:#555"></p>
<script>
fetch('/link_token').then(r=>r.json()).then(data=>{
  const handler = Plaid.create({
    token: data.link_token,
    onSuccess: (public_token, metadata) => {
      document.getElementById('status').textContent = 'Exchanging token...';
      fetch('/exchange?public_token=' + public_token)
        .then(r=>r.json())
        .then(d=>{
          document.getElementById('status').textContent = d.message;
          document.getElementById('btn').disabled = true;
        });
    },
    onExit: (err) => {
      if(err) document.getElementById('status').textContent = 'Error: ' + (err.display_message || 'Cancelled');
    }
  });
  document.getElementById('btn').onclick = () => handler.open();
});
</script>
</body>
</html>"""

done = threading.Event()


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self._respond(200, "text/html", HTML.encode())
        elif self.path == "/link_token":
            from tracker.plaid_client import create_link_token
            token = create_link_token()
            self._respond(200, "application/json", f'{{"link_token":"{token}"}}'.encode())
        elif self.path.startswith("/exchange"):
            public_token = self.path.split("public_token=")[-1]
            from tracker.plaid_client import exchange_public_token
            exchange_public_token(public_token)
            self._respond(200, "application/json", b'{"message":"Fidelity linked! You can close this window."}')
            done.set()
        else:
            self._respond(404, "text/plain", b"Not found")

    def _respond(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = 8765
    server = http.server.HTTPServer(("localhost", port), Handler)
    server.timeout = 1
    url = f"http://localhost:{port}"
    print(f"Server running at {url} — waiting for Fidelity link...")
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    while not done.is_set():
        server.handle_request()
    print("Fidelity linked! Open http://localhost:8501 to see your portfolio.")
