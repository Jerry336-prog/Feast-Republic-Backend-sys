"""Deployment configuration checks without database writes or remote calls."""

import json
import os
import subprocess
import sys
from pathlib import Path


def test_render_uses_platform_hostname_and_disables_public_debug():
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "FEAST_ENV_FILE": "/nonexistent/feast-test.env",
        "DJANGO_DEBUG": "True",
        "DJANGO_SECRET_KEY": "automated-deployment-test-secret-" * 3,
        "DATABASE_URL": "postgresql://test:test@localhost/test",
        "DJANGO_ALLOWED_HOSTS": "localhost",
        "RENDER": "true",
        "RENDER_EXTERNAL_HOSTNAME": "feast-republic-backend-sys.onrender.com",
    }
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import json; from config import settings; print(json.dumps({'debug':settings.DEBUG,'hosts':settings.ALLOWED_HOSTS,'proxy':settings.SECURE_PROXY_SSL_HEADER}))",
        ],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    assert data["debug"] is False
    assert data["hosts"] == ["localhost", "feast-republic-backend-sys.onrender.com"]
    assert data["proxy"] == ["HTTP_X_FORWARDED_PROTO", "https"]
