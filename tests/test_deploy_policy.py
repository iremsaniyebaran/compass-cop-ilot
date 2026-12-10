"""Network segmentation as code (docs/security.md -> S2.4, IEC 62443 zones and conduits; docs/network.md).

The deployment files are the policy. These checks run on every PR, so a change that opens the API to the
network, gives it a route out, makes the dataset writable or adds host access fails CI before review.
"""

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parent.parent
BASE = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
ONLINE = yaml.safe_load((ROOT / "docker-compose.online.yml").read_text(encoding="utf-8"))
HOST_ACCESS = ("privileged", "network_mode", "pid", "ipc", "devices", "userns_mode")


def test_only_two_services_and_no_host_access():
    assert set(BASE["services"]) == {"api", "web"}
    for name, svc in BASE["services"].items():
        assert not any(k in svc for k in HOST_ACCESS), name
        assert not any("docker.sock" in str(v) for v in svc.get("volumes", [])), name
        assert svc["cap_drop"] == ["ALL"] and "no-new-privileges:true" in svc["security_opt"], name


def test_api_zone_has_no_inbound_port_and_no_route_out():
    api = BASE["services"]["api"]
    assert "ports" not in api and "expose" not in api
    assert api["networks"] == ["backend"] and BASE["networks"]["backend"]["internal"] is True
    assert api["read_only"] is True


def test_incoming_data_is_one_way():
    """Crisis-room exports come in read-only: COP-ilot can't write back to where the data came from."""
    dataset = [v for v in BASE["services"]["api"]["volumes"] if "/app/data/" in v]
    assert dataset and all(v.endswith(":ro") for v in dataset)
    assert all(v.endswith(":ro") for v in BASE["services"]["web"].get("volumes", []))


def test_web_publishes_only_http_and_https():
    web = BASE["services"]["web"]
    assert sorted(p.rsplit(":", 1)[1] for p in web["ports"]) == ["443", "80"]
    assert set(web["networks"]) == {"default", "backend"}


def test_the_way_out_is_explicit_and_for_the_api_only():
    assert set(ONLINE["services"]) == {"api"}
    assert ONLINE["services"]["api"]["networks"] == ["backend", "egress"]
    assert not ONLINE["networks"]["egress"] or ONLINE["networks"]["egress"].get("internal") is not True


def test_nginx_forwards_only_to_the_api():
    conf = (ROOT / "web" / "deploy" / "api-proxy.conf").read_text(encoding="utf-8")
    targets = [line.split()[1].rstrip(";") for line in conf.splitlines() if line.strip().startswith("proxy_pass")]
    assert targets == ["http://api:8000"]
