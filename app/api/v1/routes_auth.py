ROUTES = [
    ("GET", "/api/auth/status", "handle_auth_status", False),
    ("GET", "/api/auth/me", "handle_auth_me", True),
    ("POST", "/api/auth/register", "handle_register", False),
    ("POST", "/api/auth/create-account", "handle_register", False),
    ("POST", "/api/auth/login", "handle_login", False),
    ("POST", "/api/auth/logout", "handle_logout", True),
]
