"""VPSTTT API client (simplified from crawl project)."""

from __future__ import annotations

import ipaddress
import logging
from typing import Any
from urllib.parse import urlparse, urlunparse

import requests

log = logging.getLogger(__name__)

BASE_URL = "https://proxy.webtui.vn/api.php"


def _proxy_id_from_payload(item: Any) -> int:
    if not isinstance(item, dict):
        return 0
    try:
        return int(item.get("id") or item.get("proxy_id") or 0)
    except (TypeError, ValueError):
        return 0


def _normalize_public_ip(value: Any) -> str | None:
    raw_value = str(value or "").strip()
    if not raw_value:
        return None
    try:
        ipaddress.ip_address(raw_value)
    except ValueError:
        return None
    return raw_value


def _resolve_vpsttt_base_url(base_url: str | None = None, api_port: int | None = None) -> str:
    raw = (base_url or BASE_URL).strip() or BASE_URL
    if "://" not in raw:
        raw = f"https://{raw}"
    parsed = urlparse(raw)
    scheme = parsed.scheme or "https"
    host = parsed.hostname or "proxy.webtui.vn"
    port_value: int | None = None
    if isinstance(api_port, int) and 1 <= api_port <= 65535:
        port_value = api_port
    elif parsed.port:
        port_value = parsed.port
    netloc = f"{host}:{port_value}" if port_value else host
    path = parsed.path if parsed.path not in {"", "/"} else "/api.php"
    return urlunparse((scheme, netloc, path, "", "", ""))


def _normalize_response(result: Any, *, data_key: str = "data") -> dict[str, Any]:
    if isinstance(result, dict) and result.get("success"):
        return {
            "success": True,
            "data": result.get(data_key, result.get("data", result)),
            "error": None,
            "user": result.get("user"),
            "message": result.get("message"),
        }
    if isinstance(result, list):
        return {"success": True, "data": result, "error": None}
    if isinstance(result, dict):
        return {
            "success": False,
            "data": result.get("data"),
            "error": result.get("error") or result.get("message") or "VPSTTT request failed",
        }
    return {"success": False, "data": None, "error": "Unexpected response format"}


def _request_vpsttt(
    action: str,
    api_token: str,
    *,
    base_url: str | None = None,
    api_port: int | None = None,
    method: str = "GET",
    timeout: int = 10,
    data_key: str = "data",
    **params: Any,
) -> dict[str, Any]:
    payload = {"action": action, "token": api_token, **params}
    request_url = _resolve_vpsttt_base_url(base_url, api_port)
    try:
        if method.upper() == "POST":
            response = requests.post(request_url, data=payload, timeout=timeout)
        else:
            response = requests.get(request_url, params=payload, timeout=timeout)
        if response.status_code != 200:
            error = "HTTP 429: VPSTTT rate limit" if response.status_code == 429 else f"HTTP {response.status_code}"
            return {"success": False, "data": None, "error": error, "status_code": response.status_code}
        return _normalize_response(response.json(), data_key=data_key)
    except requests.exceptions.Timeout:
        return {"success": False, "data": None, "error": "Request timeout"}
    except requests.exceptions.ConnectionError as e:
        return {"success": False, "data": None, "error": f"Connection error: {str(e)[:100]}"}
    except Exception as e:
        return {"success": False, "data": None, "error": f"Error: {str(e)[:100]}"}


def get_vpsttt_proxies(
    api_token: str,
    timeout: int = 10,
    *,
    base_url: str | None = None,
    api_port: int | None = None,
) -> dict[str, Any]:
    result = _request_vpsttt(
        "my_proxies",
        api_token,
        timeout=timeout,
        data_key="proxies",
        base_url=base_url,
        api_port=api_port,
    )
    if result["success"]:
        result["data"] = result.get("data") or []
    return result


def rotate_vpsttt_ip(
    api_token: str,
    proxy_id: int,
    timeout: int = 10,
    *,
    base_url: str | None = None,
    api_port: int | None = None,
) -> dict[str, Any]:
    result = _request_vpsttt(
        "rotate_ip",
        api_token,
        timeout=timeout,
        proxy_id=proxy_id,
        base_url=base_url,
        api_port=api_port,
    )
    if result["success"]:
        result.setdefault("message", "IP rotation initiated (takes ~60 seconds)")
    return result


def build_proxy_url(proxy_obj: dict[str, Any]) -> str:
    scheme = str(proxy_obj.get("scheme") or proxy_obj.get("proxy_type") or "http").lower()
    host = proxy_obj.get("host") or proxy_obj.get("ip_proxy") or proxy_obj.get("ip")
    port = int(proxy_obj.get("port") or proxy_obj.get("proxy_port") or 8080)
    username = proxy_obj.get("username") or ""
    password = proxy_obj.get("password") or ""
    if username and password:
        return f"{scheme}://{username}:{password}@{host}:{port}"
    return f"{scheme}://{host}:{port}"


def get_current_public_ip(proxy_url: str | None = None, timeout: int = 10) -> dict[str, Any]:
    proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None
    for url in (
        "https://api.ipify.org?format=json",
        "https://ifconfig.me/ip",
        "http://api.ipify.org?format=json",
    ):
        try:
            response = requests.get(url, proxies=proxies, timeout=timeout)
            if response.status_code == 200:
                if "json" in response.headers.get("content-type", ""):
                    data = response.json()
                    ip = data.get("ip") or data.get("origin") or "Unknown"
                else:
                    ip = response.text.strip()
                return {"success": True, "ip": ip}
        except Exception:
            continue
    return {"success": False, "error": "Unable to resolve public IP"}


def test_proxy_public_ip(proxy_obj: dict[str, Any], timeout: int = 10) -> dict[str, Any]:
    return get_current_public_ip(build_proxy_url(proxy_obj), timeout=timeout)


def parse_vpsttt_to_proxy_object(api_token: str, vpsttt_data: dict[str, Any]) -> dict[str, Any]:
    proxy_id = vpsttt_data.get("id") or vpsttt_data.get("proxy_id")
    ip = str(vpsttt_data.get("ip_proxy") or vpsttt_data.get("ip") or vpsttt_data.get("host") or "").strip()
    raw_port = vpsttt_data.get("proxy_port") or vpsttt_data.get("port", 8080)
    auth_type = str(vpsttt_data.get("auth_type", "whitelist") or "whitelist").strip().lower()
    if auth_type != "whitelist":
        raise ValueError(f"Unsupported VPSTTT auth_type='{auth_type}'")
    if not ip:
        raise ValueError("VPSTTT proxy payload missing host/ip")
    port = int(raw_port)
    proxy_type = str(vpsttt_data.get("type") or vpsttt_data.get("proxy_type") or "http").lower()
    scheme = "socks5" if proxy_type == "socks5" else "http"
    return {
        "api_token": api_token,
        "proxy_id": int(proxy_id) if str(proxy_id).isdigit() else proxy_id,
        "scheme": scheme,
        "host": ip,
        "port": port,
        "username": "",
        "password": "",
        "auth_type": auth_type,
        "current_ip": _normalize_public_ip(vpsttt_data.get("ip_public")),
        "proxy_type": proxy_type,
    }


def test_vpsttt_connection(
    api_token: str,
    timeout: int = 10,
    *,
    base_url: str | None = None,
    api_port: int | None = None,
) -> dict[str, Any]:
    result = get_vpsttt_proxies(api_token, timeout=timeout, base_url=base_url, api_port=api_port)
    if not result["success"]:
        return {"success": False, "error": result.get("error"), "message": "Failed to connect to VPSTTT API"}
    proxies = result.get("data") or []
    return {
        "success": True,
        "message": "Connected to VPSTTT API successfully",
        "proxies_count": len(proxies),
        "proxies": proxies,
    }


def select_proxy(
    api_token: str,
    *,
    base_url: str | None = None,
    api_port: int | None = None,
    proxy_id: int = 0,
) -> dict[str, Any] | None:
    """Return parsed proxy object, optionally filtered by proxy_id."""
    import random

    result = get_vpsttt_proxies(api_token, base_url=base_url, api_port=api_port)
    if not result.get("success"):
        return None
    raw_list = result.get("data") or []
    if proxy_id:
        raw_list = [p for p in raw_list if _proxy_id_from_payload(p) == proxy_id]
    if not raw_list:
        return None
    chosen = random.choice(raw_list)
    return parse_vpsttt_to_proxy_object(api_token, chosen)
