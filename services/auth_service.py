"""Microsoft OAuth + Offline аккаунты с правильной генерацией UUID и миграцией."""
from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Dict, List, Optional

import minecraft_launcher_lib as mll

from domain.events import EventBus, ToastRequest
from domain.models import Account, AccountType
from infrastructure.config import AppConfig
from infrastructure.logger import get_logger

_log = get_logger("auth")


class AuthError(Exception):
    pass


class AuthService:
    def __init__(self, config: AppConfig, accounts_file: Path,
                 event_bus: EventBus, redirect_port: int = 17458) -> None:
        self.config = config
        self.accounts_file = accounts_file
        self.events = event_bus
        self.redirect_port = redirect_port
        self.redirect_uri = f"http://127.0.0.1:{redirect_port}/auth"
        self._accounts: List[Account] = []
        self._selected_id: Optional[str] = None
        self._load_accounts()
        # НОВОЕ: мигрируем старые аккаунты
        self._migrate_offline_accounts()

    @staticmethod
    def _generate_offline_uuid(username: str) -> str:
        """Генерация UUID как в Java: UUID.nameUUIDFromBytes(("OfflinePlayer:" + name).getBytes("UTF-8"))"""
        raw = f"OfflinePlayer:{username}".encode("utf-8")
        md5_bytes = bytearray(hashlib.md5(raw).digest())
        # Версия 3 (MD5)
        md5_bytes[6] = (md5_bytes[6] & 0x0F) | 0x30
        # Variant = RFC 4122
        md5_bytes[8] = (md5_bytes[8] & 0x3F) | 0x80
        uuid_obj = uuid.UUID(bytes=bytes(md5_bytes))
        return str(uuid_obj).replace("-", "")

    def _migrate_offline_accounts(self) -> None:
        """Миграция старых offline-аккаунтов с неправильными UUID и токенами."""
        migrated = False
        for acc in self._accounts:
            if acc.account_type != AccountType.OFFLINE:
                continue

            # Проверяем, правильный ли UUID
            expected_uuid = self._generate_offline_uuid(acc.username)
            if acc.uuid != expected_uuid or acc.access_token != "0":
                _log.info("Migrating offline account",
                          username=acc.username,
                          old_uuid=acc.uuid[:12] + "...",
                          new_uuid=expected_uuid[:12] + "...",
                          old_token=acc.access_token)

                acc.uuid = expected_uuid
                acc.id = expected_uuid
                acc.access_token = "0"
                acc.expires_at = 0  # не истекает
                migrated = True

        if migrated:
            # Обновляем selected_id если он изменился
            old_selected = self._selected_id
            if old_selected:
                # Ищем аккаунт по username (так как UUID изменился)
                for acc in self._accounts:
                    if acc.account_type == AccountType.OFFLINE:
                        # Если старый selected_id был UUID этого аккаунта (но другой)
                        expected = self._generate_offline_uuid(acc.username)
                        if old_selected != expected and (
                            old_selected == str(uuid.uuid3(uuid.NAMESPACE_DNS, f"Offline:{acc.username}"))
                            or old_selected == str(uuid.uuid3(uuid.NAMESPACE_DNS, acc.username))
                        ):
                            self._selected_id = expected
                            break

            self._save_accounts()
            _log.info("Offline accounts migration completed")

    def get_accounts(self) -> List[Account]:
        return list(self._accounts)

    def get_selected(self) -> Optional[Account]:
        if not self._selected_id:
            return self._accounts[0] if self._accounts else None
        return next((a for a in self._accounts if a.id == self._selected_id), None)

    def set_selected(self, account_id: str) -> None:
        if any(a.id == account_id for a in self._accounts):
            self._selected_id = account_id
            self._save_accounts()

    def add_offline(self, username: str) -> Account:
        """Создать автономный (offline) аккаунт для пиратских серверов."""
        username = username.strip()
        if not username or len(username) < 2 or len(username) > 16:
            raise AuthError("Никнейм должен быть от 2 до 16 символов")
        if not all(c.isalnum() or c == "_" for c in username):
            raise AuthError("Никнейм может содержать только буквы, цифры и '_'")

        offline_uuid = self._generate_offline_uuid(username)
        _log.info("Creating offline account", username=username, uuid=offline_uuid)

        account = Account(
            id=offline_uuid,
            username=username,
            account_type=AccountType.OFFLINE,
            access_token="0",  # КРИТИЧНО: именно "0" для multiplayer
            uuid=offline_uuid,
            expires_at=0,  # не истекает
        )

        # Удаляем старый с таким же именем
        self._accounts = [
            a for a in self._accounts
            if not (a.account_type == AccountType.OFFLINE
                    and a.username.lower() == username.lower())
        ]
        self._accounts.append(account)
        self._selected_id = account.id
        self._save_accounts()

        return account

    def remove_account(self, account_id: str) -> None:
        self._accounts = [a for a in self._accounts if a.id != account_id]
        if self._selected_id == account_id:
            self._selected_id = self._accounts[0].id if self._accounts else None
        self._save_accounts()

    def start_ms_login_async(self, on_success: Callable[[Account], None],
                             on_error: Callable[[str], None]) -> None:
        def _worker():
            try:
                client_id = self.config.MS_CLIENT_ID
                url, state, verifier = mll.microsoft_account.get_secure_login_data(
                    client_id, self.redirect_uri
                )
                import webbrowser
                webbrowser.open(url)

                auth_code_holder: Dict[str, Optional[str]] = {"code": None, "error": None}
                server = self._start_redirect_server(auth_code_holder, state)

                deadline = time.time() + 300
                while time.time() < deadline:
                    if auth_code_holder["error"]:
                        raise AuthError(f"Auth error: {auth_code_holder['error']}")
                    if auth_code_holder["code"]:
                        break
                    time.sleep(0.2)
                else:
                    server.shutdown()
                    raise AuthError("Таймаут авторизации (5 минут)")

                server.shutdown()
                auth_code = auth_code_holder["code"]

                code = mll.microsoft_account.parse_auth_code_url(auth_code, state)
                login_data = mll.microsoft_account.complete_login(
                    client_id, self.redirect_uri, code, verifier
                )

                account = Account(
                    id=login_data["id"],
                    username=login_data["name"],
                    account_type=AccountType.MICROSOFT,
                    access_token=login_data["access_token"],
                    uuid=login_data["id"],
                    refresh_token=login_data.get("refresh_token", ""),
                    expires_at=int(time.time() + 86400),
                )

                self._accounts = [a for a in self._accounts if a.id != account.id]
                self._accounts.append(account)
                self._selected_id = account.id
                self._save_accounts()
                on_success(account)
            except Exception as e:
                _log.exception("MS login failed")
                on_error(str(e))

        threading.Thread(target=_worker, daemon=True, name="ms-auth").start()

    def _start_redirect_server(self, holder: Dict, expected_state: str):
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from urllib.parse import parse_qs, urlparse

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urlparse(self.path)
                if parsed.path != "/auth":
                    self._send(404, "Not found")
                    return
                qs = parse_qs(parsed.query)
                if qs.get("state", [""])[0] != expected_state:
                    holder["error"] = "State mismatch"
                    self._send(400, "State mismatch")
                    return
                if "error" in qs:
                    holder["error"] = qs["error"][0]
                    self._send(400, f"Error: {qs['error'][0]}")
                    return
                code = qs.get("code", [None])[0]
                if not code:
                    holder["error"] = "No code"
                    self._send(400, "No code received")
                    return
                holder["code"] = self.path
                self._send(200, self._success_html())

            def _send(self, status: int, body: str) -> None:
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body.encode("utf-8"))

            def log_message(self, fmt, *args):
                pass

        server = HTTPServer(("127.0.0.1", self.redirect_port), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    def _success_html(self) -> str:
        return """<!DOCTYPE html><html><head><meta charset='utf-8'><title>Boba Launcher</title>
<style>body{font-family:Inter,system-ui;background:#141414;color:#fff;display:flex;align-items:center;justify-content:center;height:100vh;margin:0}
.card{background:#1a1a1a;padding:48px;border-radius:16px;text-align:center;border:1px solid #2a2a2a;max-width:480px}
.check{width:72px;height:72px;border-radius:50%;background:#1BD96A;display:flex;align-items:center;justify-content:center;margin:0 auto 24px;font-size:42px;color:#0A2615}
h1{margin:0 0 12px;font-size:24px}p{color:#b0b0b0;margin:0 0 24px}</style></head><body>
<div class='card'><div class='check'>✓</div><h1>Авторизация успешна!</h1><p>Можете закрыть эту вкладку.</p></div>
<script>setTimeout(()=>window.close(),3000)</script></body></html>"""

    def _load_accounts(self) -> None:
        if not self.accounts_file.exists():
            return
        try:
            raw = json.loads(self.accounts_file.read_text(encoding="utf-8"))
            self._accounts = [
                Account(
                    id=a["id"], username=a["username"],
                    account_type=AccountType(a.get("account_type", "offline")),
                    access_token=a.get("access_token", ""),
                    uuid=a.get("uuid", ""),
                    refresh_token=a.get("refresh_token", ""),
                    expires_at=int(a.get("expires_at", 0)),
                ) for a in raw.get("accounts", [])
            ]
            self._selected_id = raw.get("selected_id")
        except Exception as e:
            _log.error("Failed to load accounts", error=str(e))

    def _save_accounts(self) -> None:
        try:
            data = {
                "selected_id": self._selected_id,
                "accounts": [
                    {"id": a.id, "username": a.username, "account_type": a.account_type.value,
                     "access_token": a.access_token, "uuid": a.uuid, "refresh_token": a.refresh_token,
                     "expires_at": a.expires_at} for a in self._accounts
                ],
            }
            self.accounts_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            _log.error("Failed to save accounts", error=str(e))