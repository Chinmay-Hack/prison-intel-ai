"""The small HTTPS server that phones open to join a call.

Browsers give a page the microphone only over HTTPS, so this server has a certificate of its own.
Nobody outside has signed it, which is why a phone shows a warning the first time. The connection
is encrypted all the same. It listens on the local network and serves nothing but the joining page
(routers/phone.py). The officers' app cannot be reached through it.
"""

import datetime
import ipaddress
import logging
import socket
import threading
import time

import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from app.core.config import get_settings
from app.core.security import hash_token

logger = logging.getLogger("uvicorn.error")

HOTSPOT = "192.168.137.1"  # what Windows gives a computer that shares its connection
DAYS = 397  # phones refuse certificates that are valid for longer
START_SECONDS = 10


class _GoneQuietly(logging.Filter):
    """Phones vanish all the time. Windows makes asyncio print a page of text for each one."""

    def filter(self, record: logging.LogRecord) -> bool:
        error = record.exc_info[1] if record.exc_info else None
        return not (isinstance(error, ConnectionResetError)
                    and "_call_connection_lost" in record.getMessage())


_server: uvicorn.Server | None = None
_problem = "the joining page is not running."


def addresses() -> list[str]:
    """Addresses of this computer that a phone may reach, the most likely one first."""
    chosen = get_settings().phone_host
    found = [chosen] if chosen else []
    known: list[str] = []
    try:
        known = [item[4][0] for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    if HOTSPOT in known:
        found.append(HOTSPOT)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("10.254.254.254", 9))  # sends nothing, only asks for the route
            found.append(probe.getsockname()[0])
        except OSError:
            pass
    found += known
    return [ip for ip in dict.fromkeys(found) if not ip.startswith(("127.", "169.254."))]


def is_open() -> bool:
    return _server is not None and _server.started and not _server.should_exit


def problem() -> str:
    return _problem


def _password() -> bytes:
    return hash_token("phone door" + get_settings().data_encryption_key).encode()


def certificate() -> tuple[str, str]:
    """Kept while it is valid for the addresses in use, so a phone is warned only once."""
    folder = get_settings().tls_dir
    folder.mkdir(parents=True, exist_ok=True)
    cert_file, key_file = folder / "phone-cert.pem", folder / "phone-key.pem"
    now = datetime.datetime.now(datetime.UTC)
    wanted = {ipaddress.ip_address(ip) for ip in (*addresses(), "127.0.0.1") if ip[0].isdigit()}
    if cert_file.is_file() and key_file.is_file():
        try:
            old = x509.load_pem_x509_certificate(cert_file.read_bytes())
            serialization.load_pem_private_key(key_file.read_bytes(), _password())
            names = old.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            known = set(names.get_values_for_type(x509.IPAddress))
            if old.not_valid_after_utc > now + datetime.timedelta(days=7) and wanted <= known:
                return str(cert_file), str(key_file)
            wanted |= known
        except (ValueError, TypeError, x509.ExtensionNotFound):
            pass
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Prison Intel AI on this network")])
    cert = (
        x509.CertificateBuilder().subject_name(name).issuer_name(name)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(hours=1))
        .not_valid_after(now + datetime.timedelta(days=DAYS))
        .add_extension(x509.SubjectAlternativeName(
            [x509.IPAddress(ip) for ip in sorted(wanted)] + [x509.DNSName("localhost")]), False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
        .sign(key, hashes.SHA256())
    )
    key_file.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(_password())))
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return str(cert_file), str(key_file)


def start() -> None:
    global _server, _problem
    settings = get_settings()
    if not settings.run_worker or not settings.phone_port:
        _problem = "joining by phone is switched off (PHONE_PORT)."
        return
    from app.routers.phone import door

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("0.0.0.0", settings.phone_port))
        cert_file, key_file = certificate()
    except OSError as error:
        _problem = f"port {settings.phone_port} cannot be used ({error.strerror})."
        logger.error("The joining page for phones did not start: %s", _problem)
        return
    server = uvicorn.Server(uvicorn.Config(
        door, host="0.0.0.0", port=settings.phone_port, ssl_certfile=cert_file,
        ssl_keyfile=key_file, ssl_keyfile_password=_password().decode(), access_log=False,
        log_level="warning", lifespan="off", server_header=False, timeout_graceful_shutdown=2,
    ))
    logging.getLogger("asyncio").addFilter(_GoneQuietly())
    thread = threading.Thread(target=server.run, name="phone door", daemon=True)
    thread.start()
    deadline = time.monotonic() + START_SECONDS
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.05)
    if not server.started:
        _problem = "the joining page did not start. See the server log."
        logger.error("The joining page for phones did not start")
        return
    _server = server
    logger.info("Phones can join on %s", ", ".join(
        f"https://{ip}:{settings.phone_port}" for ip in addresses()) or "no network address")


def stop() -> None:
    global _server
    if _server:
        _server.should_exit = True
        _server = None
