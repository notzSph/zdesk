ROUTES = [
    ("GET", "/api/overview", "handle_overview", True),
    ("GET", "/api/projects", "handle_list_projects", True),
    ("GET", "/api/projects/{project_id}", "handle_get_project", True),
    ("GET", "/api/records", "handle_list_records", True),
    ("GET", "/api/records/{record_id}", "handle_get_record", True),
    ("POST", "/api/records", "handle_create_record", True),
    ("PATCH", "/api/records/{record_id}", "handle_update_record", True),
]
