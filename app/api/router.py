from dataclasses import dataclass

from .v1.routes_auth import ROUTES as AUTH_ROUTES
from .v1.routes_workspace import ROUTES as WORKSPACE_ROUTES


@dataclass(frozen=True)
class RouteMatch:
    handler_name: str
    protected: bool
    params: dict[str, str]


class ApiRouter:
    def __init__(self) -> None:
        self.routes = AUTH_ROUTES + WORKSPACE_ROUTES

    def resolve(self, method: str, path: str) -> RouteMatch | None:
        requested_parts = path.strip("/").split("/")

        for route_method, route_path, handler_name, protected in self.routes:
            if route_method != method:
                continue

            route_parts = route_path.strip("/").split("/")
            if len(route_parts) != len(requested_parts):
                continue

            params: dict[str, str] = {}
            for route_part, requested_part in zip(route_parts, requested_parts):
                if route_part.startswith("{") and route_part.endswith("}"):
                    params[route_part[1:-1]] = requested_part
                elif route_part != requested_part:
                    break
            else:
                return RouteMatch(handler_name, protected, params)

        return None


api_router = ApiRouter()
