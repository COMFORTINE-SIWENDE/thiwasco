from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from app.core.config import settings
from app.db import SessionLocal
from app.security import create_token, decode_token
from app.services.water_quality import AuthError, ConflictError, NotFoundError, ValidationError, WaterQualityService, model_dict


STATIC_DIR = Path(__file__).resolve().parent / "static"


class ApiError(Exception):
    def __init__(self, status: HTTPStatus, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class ThiwascoRequestHandler(BaseHTTPRequestHandler):
    server_version = "ThiwascoPrototype/0.1"

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")

    def do_PUT(self) -> None:
        self._handle("PUT")

    def do_DELETE(self) -> None:
        self._handle("DELETE")

    def log_message(self, format: str, *args: Any) -> None:
        if settings.debug:
            super().log_message(format, *args)

    def _handle(self, method: str) -> None:
        db = SessionLocal()
        try:
            service = WaterQualityService(db)
            body = self._json_body()
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            if method == "GET" and self._try_static_route(path):
                return
            query = parse_qs(parsed.query)
            response = self._dispatch(method, path, query, body, service)
            self._send_json(response)
        except ApiError as exc:
            self._send_json({"error": exc.message}, exc.status)
        except ValidationError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except ConflictError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.CONFLICT)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except NotFoundError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
        except AuthError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
        except Exception as exc:
            detail = str(exc) if settings.debug else "Internal server error"
            self._send_json({"error": detail}, HTTPStatus.INTERNAL_SERVER_ERROR)
        finally:
            db.close()

    def _dispatch(
        self,
        method: str,
        path: str,
        query: dict[str, list[str]],
        body: dict[str, Any],
        service: WaterQualityService,
    ) -> Any:
        parts = [part for part in path.split("/") if part]
        if method == "GET" and path == "/":
            return {"message": "THIWASCO Smart Water Surveillance backend is running", "environment": settings.environment}
        if parts[:1] == ["auth"]:
            return self._auth_routes(method, parts, body, service)
        if method == "POST" and parts == ["sensors", "data"]:
            self._require_sensor_key()
            return service.ingest_sensor_data(body)

        user_id = self._require_user()

        if method == "GET" and parts == ["sensors"]:
            return [model_dict(sensor) for sensor in service.list_sensors()]
        if method == "GET" and len(parts) == 2 and parts[0] == "sensors":
            return model_dict(service.get_sensor(int(parts[1])))
        if method == "GET" and len(parts) == 3 and parts[0] == "sensors" and parts[2] == "readings":
            return [model_dict(r) for r in service.sensor_readings(int(parts[1]), int(query.get("limit", ["100"])[0]))]
        if method == "PUT" and len(parts) == 3 and parts[0] == "sensors" and parts[2] == "status":
            return model_dict(service.update_sensor_status(int(parts[1]), body["status"]))
        if method == "GET" and parts == ["monitoring", "current"]:
            return service.current_readings()
        if method == "GET" and parts == ["monitoring", "parameters"]:
            return [model_dict(t) for t in service.list_thresholds()]
        if method == "GET" and parts == ["monitoring", "alerts", "active"]:
            return [model_dict(a) for a in service.list_alerts(active_only=True)]
        if method == "GET" and parts == ["monitoring", "history"]:
            return [model_dict(r) for r in service.monitoring_history(int(query.get("limit", ["500"])[0]))]
        if method == "GET" and parts == ["alerts"]:
            return [model_dict(a) for a in service.list_alerts()]
        if method == "GET" and parts == ["alerts", "stats"]:
            return service.alert_stats()
        if method == "GET" and len(parts) == 2 and parts[0] == "alerts":
            return model_dict(service.get_alert(int(parts[1])))
        if method == "POST" and len(parts) == 3 and parts[0] == "alerts" and parts[2] == "acknowledge":
            return model_dict(service.acknowledge_alert(int(parts[1]), user_id))
        if method == "POST" and len(parts) == 3 and parts[0] == "alerts" and parts[2] == "resolve":
            return model_dict(service.resolve_alert(int(parts[1])))
        if method == "GET" and parts == ["reports"]:
            return [model_dict(r) for r in service.list_reports()]
        if method == "POST" and parts == ["reports", "generate"]:
            return model_dict(service.generate_report(body, user_id))
        if method == "GET" and len(parts) == 3 and parts[0] == "reports" and parts[2] == "download":
            report = service.get_report(int(parts[1]))
            return model_dict(report) | {"content": report.summary}
        if method == "DELETE" and len(parts) == 2 and parts[0] == "reports":
            service.delete_report(int(parts[1]))
            return {"deleted": True}
        if method == "GET" and parts == ["admin", "thresholds"]:
            return [model_dict(t) for t in service.list_thresholds()]
        if method == "PUT" and parts == ["admin", "thresholds"]:
            return [model_dict(t) for t in service.update_thresholds(body)]
        if method == "GET" and parts == ["admin", "users"]:
            return [self._public_user(u) for u in service.list_users()]
        if method == "POST" and parts == ["admin", "users"]:
            return self._public_user(service.create_user(body))
        if method == "DELETE" and len(parts) == 3 and parts[:2] == ["admin", "users"]:
            service.delete_user(int(parts[2]))
            return {"deleted": True}
        if method == "GET" and parts == ["admin", "health"]:
            return service.health()
        raise ApiError(HTTPStatus.NOT_FOUND, "Endpoint not found")

    def _auth_routes(self, method: str, parts: list[str], body: dict[str, Any], service: WaterQualityService) -> Any:
        if method == "GET" and parts == ["auth", "setup-status"]:
            return {"setup_required": service.setup_required()}
        if method == "POST" and parts == ["auth", "setup"]:
            user = service.create_first_admin(body)
            return {"access_token": create_token(str(user.id)), "token_type": "bearer", "user": self._public_user(user)}
        if method == "POST" and parts == ["auth", "login"]:
            user = service.login(body.get("email", ""), body.get("password", ""))
            return {"access_token": create_token(str(user.id)), "token_type": "bearer", "user": self._public_user(user)}
        if method == "POST" and parts == ["auth", "refresh"]:
            return {"access_token": create_token(str(self._require_user())), "token_type": "bearer"}
        if method == "POST" and parts == ["auth", "logout"]:
            return {"logged_out": True}
        if method == "GET" and parts == ["auth", "me"]:
            return self._public_user(service.current_user(self._require_user()))
        raise ApiError(HTTPStatus.NOT_FOUND, "Endpoint not found")

    def _json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        try:
            data = json.loads(self.rfile.read(length).decode())
        except json.JSONDecodeError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, "Request body must be valid JSON") from exc
        if not isinstance(data, dict):
            raise ApiError(HTTPStatus.BAD_REQUEST, "Request body must be a JSON object")
        return data

    def _require_sensor_key(self) -> None:
        if self.headers.get("X-Sensor-Api-Key") != settings.sensor_api_key:
            raise ApiError(HTTPStatus.UNAUTHORIZED, "Invalid sensor API key")

    def _require_user(self) -> int:
        header = self.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            raise ApiError(HTTPStatus.UNAUTHORIZED, "Missing bearer token")
        payload = decode_token(header.removeprefix("Bearer ").strip())
        if payload is None:
            raise ApiError(HTTPStatus.UNAUTHORIZED, "Invalid or expired token")
        return int(payload["sub"])

    def _public_user(self, user: Any) -> dict[str, Any]:
        data = model_dict(user)
        data.pop("password_hash", None)
        return data

    def _try_static_route(self, path: str) -> bool:
        if path == "/login":
            self._send_file(STATIC_DIR / "login.html")
            return True
        if path == "/dashboard":
            self._send_file(STATIC_DIR / "dashboard.html")
            return True
        if not path.startswith("/static/"):
            return False
        relative_path = path.removeprefix("/static/")
        if not relative_path or ".." in Path(relative_path).parts:
            raise ApiError(HTTPStatus.NOT_FOUND, "Static asset not found")
        self._send_file(STATIC_DIR / relative_path)
        return True

    def _send_file(self, path: Path) -> None:
        resolved_path = path.resolve()
        if not resolved_path.is_file() or STATIC_DIR not in resolved_path.parents:
            raise ApiError(HTTPStatus.NOT_FOUND, "Static asset not found")
        raw = resolved_path.read_bytes()
        content_type = mimetypes.guess_type(resolved_path.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK.value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, default=str).encode()
        self.send_response(status.value)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def run_server() -> None:
    server = ThreadingHTTPServer((settings.host, settings.port), ThiwascoRequestHandler)
    print(f"{settings.app_name} listening on http://{settings.host}:{settings.port}")
    server.serve_forever()
