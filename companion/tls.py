"""Encrypted access for phones. The Mac signs its own certificate; pairing hands phones its fingerprint."""
import base64
import hashlib
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import ssl
import subprocess


def identity(directory):
    """(certificate file, key file, fingerprint). Made once; replacing it means pairing every device again."""
    certificate, key = Path(directory) / "tls-cert.pem", Path(directory) / "tls-key.pem"
    if not (certificate.is_file() and key.is_file()):
        openssl = "/usr/bin/openssl" if Path("/usr/bin/openssl").is_file() else shutil.which("openssl")
        if not openssl: raise RuntimeError("Phones cannot connect: openssl is missing on this computer.")
        made = [path.with_suffix(".new") for path in (certificate, key)]
        for path in made: os.close(os.open(path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600))
        subprocess.run([openssl, "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
            "-pkeyopt", "ec_param_enc:named_curve", "-addext", "basicConstraints=critical,CA:FALSE", "-nodes", "-days", "7300",  # Phones reject a spelled-out curve.
            "-subj", "/CN=Z Coder companion", "-out", str(made[0]), "-keyout", str(made[1])], check=True, capture_output=True, timeout=30)
        made[1].replace(key); made[0].replace(certificate)
    der = ssl.PEM_cert_to_DER_cert(certificate.read_text())
    return certificate, key, base64.urlsafe_b64encode(hashlib.sha256(der).digest()).decode().rstrip("=")


class SecureServer(ThreadingHTTPServer):
    """Handshakes run in each request's own thread, so one silent client cannot hold up the others."""
    def __init__(self, address, handler, certificate, key):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(certificate, key)

        class Secure(handler):
            timeout = 20
            def setup(self):
                self.request.settimeout(self.timeout)
                self.request = context.wrap_socket(self.request, server_side=True)
                super().setup()
            def finish(self):
                super().finish(); self.request.close()

        super().__init__(address, Secure)

    def handle_error(self, request, client_address):
        pass  # Port scans, dropped phones and wrong protocols are normal on a network.
