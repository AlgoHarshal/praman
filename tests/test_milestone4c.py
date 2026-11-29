"""Public tunnel safeguards, exercised only with temporary databases."""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest
from werkzeug.security import check_password_hash

import app as app_module
import manage
from app import create_app
from services.db import connect

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = "https://a1b2.trycloudflare.com"
STRONG_KEY = "s" * 40


def temporary_app(tmp_path, **overrides):
    config = {"TESTING": True, "DATABASE": str(tmp_path / "test.db"),
              "SECRET_KEY": STRONG_KEY, "ADMIN_PASS": "strong-admin-password",
              "BASE_URL": "http://localhost:5000"}
    config.update(overrides)
    application = create_app(config)
    application.view_functions["verification.verify_token"] = lambda token: f"verified {token}"
    application.add_url_rule("/verify/<token>", "dummy_verify_post", lambda token: f"verified {token}", methods=["POST"])
    return application


def test_public_host_allows_only_health_verify_and_static(tmp_path, monkeypatch):
    application = temporary_app(tmp_path)
    client = application.test_client()
    host = {"Host": "A1B2.TRYCLOUDFLARE.COM:443"}
    monkeypatch.setattr(app_module, "get_db", lambda: pytest.fail("healthz touched the database"))
    health = client.get("/healthz", headers=host)
    assert health.status_code == 200 and health.data == b"ok"
    assert health.mimetype == "text/plain" and health.headers["Cache-Control"] == "no-store"
    assert client.head("/healthz", headers=host).status_code == 200
    monkeypatch.undo()
    assert client.get("/verify/x", headers=host).data == b"verified x"
    assert client.post("/verify/x", headers=host).data == b"verified x"
    assert client.get("/static/js/app.js", headers=host).status_code == 200
    assert client.head("/static/js/app.js", headers=host).status_code == 200
    private_paths = ("/login", "/dashboard", "/certificates", "/history", "/api/anything", "/dev/cert")
    for path in private_paths:
        response = client.get(path, headers=host)
        assert response.status_code == 404 and response.data == b"Not found", path
        assert response.mimetype == "text/plain" and "Set-Cookie" not in response.headers
    blocked_post = client.post("/login", headers=host)
    assert blocked_post.status_code == 404 and blocked_post.data == b"Not found"
    assert "Set-Cookie" not in blocked_post.headers
    assert client.post("/static/js/app.js", headers=host).data == b"Not found"


def test_local_browser_paths_and_cf_ray_public_detection(tmp_path):
    client = temporary_app(tmp_path).test_client()
    local = {"Host": "127.0.0.1:5000"}
    assert client.get("/login", headers=local).status_code == 200
    for path in ("/dashboard", "/certificates", "/history"):
        response = client.get(path, headers=local)
        assert response.status_code == 302 and response.headers["Location"].endswith("/login")
    assert client.get("/api/anything", headers=local).status_code == 401
    assert client.get("/dev/cert", headers=local).status_code == 200
    assert client.get("/healthz", headers=local).data == b"ok"
    ray = {"Host": "localhost:5000", "Cf-Ray": "abc-xyz"}
    assert client.get("/verify/x", headers=ray).data == b"verified x"
    for path in ("/login", "/dashboard", "/api/anything", "/dev/cert"):
        response = client.get(path, headers=ray)
        assert response.status_code == 404 and response.data == b"Not found"
        assert "Set-Cookie" not in response.headers


def test_public_startup_refuses_debug_weak_key_and_default_admin(tmp_path, monkeypatch):
    secure = {"BASE_URL": PUBLIC, "SECRET_KEY": STRONG_KEY, "ADMIN_PASS": "strong-admin-password"}
    assert temporary_app(tmp_path / "secure", **secure)
    with pytest.raises(RuntimeError, match="debug mode"):
        temporary_app(tmp_path / "debug", **{**secure, "DEBUG": True})
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        temporary_app(tmp_path / "weak", **{**secure, "SECRET_KEY": "dev-secret-key"})
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        temporary_app(tmp_path / "short", **{**secure, "SECRET_KEY": "short"})
    temporary_app(tmp_path / "default_admin", ADMIN_PASS="change-me")
    with pytest.raises(RuntimeError, match="admin password"):
        temporary_app(tmp_path / "default_admin", **secure)
    monkeypatch.setenv("FLASK_DEBUG", "1")
    with pytest.raises(RuntimeError, match="debug mode"):
        temporary_app(tmp_path / "env_debug", **secure)
    assert temporary_app(tmp_path / "local", BASE_URL="http://127.0.0.1:5000",
                         DEBUG=True, SECRET_KEY="dev-secret-key", ADMIN_PASS="change-me")


def test_real_environment_precedes_dotenv(tmp_path, monkeypatch):
    source = (ROOT / "config.py").read_text()
    (tmp_path / "config.py").write_text(source)
    (tmp_path / ".env").write_text("BASE_URL=https://from-dotenv.example\nPUBLIC_HOST_SUFFIXES=.from-dotenv.example\n")
    monkeypatch.setenv("BASE_URL", "https://from-environment.example")
    monkeypatch.setenv("PUBLIC_HOST_SUFFIXES", ".from-environment.example")
    spec = importlib.util.spec_from_file_location("isolated_praman_config", tmp_path / "config.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.Config.BASE_URL == "https://from-environment.example"
    assert module.Config.PUBLIC_HOST_SUFFIXES == ".from-environment.example"


def test_manage_set_password_and_list_users_use_configured_temp_db(tmp_path, monkeypatch, capsys):
    application = temporary_app(tmp_path)
    monkeypatch.setenv("DATABASE", application.config["DATABASE"])
    replies = iter(("new-long-password", "new-long-password"))
    monkeypatch.setattr(manage, "getpass", lambda prompt: next(replies))
    assert manage.main(["set-password", "admin"]) == 0
    assert capsys.readouterr().out.strip() == "OK"
    connection = connect(application.config["DATABASE"])
    try:
        stored = connection.execute("SELECT password_hash FROM users WHERE username='admin'").fetchone()[0]
        assert check_password_hash(stored, "new-long-password")
        assert not check_password_hash(stored, "strong-admin-password")
    finally:
        connection.close()
    assert manage.main(["list-users"]) == 0
    assert capsys.readouterr().out.strip() == "admin admin"
    replies = iter(("too-short", "too-short"))
    monkeypatch.setattr(manage, "getpass", lambda prompt: next(replies))
    assert manage.main(["set-password", "admin"]) == 1
    assert "at least 10" in capsys.readouterr().err
    connection = connect(application.config["DATABASE"])
    assert check_password_hash(connection.execute("SELECT password_hash FROM users WHERE username='admin'").fetchone()[0], "new-long-password")
    connection.close()


def test_direct_public_startup_refusal_is_one_line(tmp_path):
    environment = {**os.environ, "BASE_URL": PUBLIC, "DATABASE": str(tmp_path / "test.db"),
                   "SECRET_KEY": "short", "ADMIN_PASS": "strong-admin-password", "FLASK_DEBUG": "0"}
    result = subprocess.run([sys.executable, str(ROOT / "app.py")], cwd=ROOT,
                            env=environment, text=True, capture_output=True, timeout=15)
    assert result.returncode != 0
    assert result.stderr.strip().splitlines() == [
        "Refusing public startup: SECRET_KEY must be non-default and at least 32 characters."]


def test_public_script_syntax_and_cloudflared_url_pattern(tmp_path):
    script = ROOT / "scripts" / "run_public.sh"
    assert script.stat().st_mode & 0o111
    subprocess.run(["bash", "-n", str(script)], check=True)
    content = script.read_text()
    import re
    pattern = re.search(r"grep -Eo '([^']+)'", content).group(1)
    sample = """2026-11-29 INF Thank you for trying Cloudflare Tunnel\n2026-11-29 INF Visit it at:\n2026-11-29 INF https://happy-green-owl.trycloudflare.com\n2026-11-29 INF tunnel connected\n"""
    extracted = subprocess.run(["grep", "-Eo", pattern], input=sample, text=True,
                               capture_output=True, check=True).stdout.strip()
    assert extracted == "https://happy-green-owl.trycloudflare.com"
    ignored = subprocess.run(["git", "check-ignore", "-q", "instance/tunnel.log"], cwd=ROOT)
    assert ignored.returncode == 0
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", "instance/tunnel.log"],
                             cwd=ROOT, capture_output=True)
    assert tracked.returncode != 0
