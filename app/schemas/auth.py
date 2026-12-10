from dataclasses import dataclass


@dataclass(frozen=True)
class Credentials:
    email: str
    password: str

    @classmethod
    def from_payload(cls, payload: dict) -> "Credentials":
        email = required_text(payload, "email", max_length=254).lower()
        password = required_text(payload, "password", max_length=128)

        if "@" not in email or email.endswith("@") or email.startswith("@"):
            raise ValueError("Enter a valid sample email address")

        return cls(email=email, password=password)


@dataclass(frozen=True)
class RegistrationRequest(Credentials):
    @classmethod
    def from_payload(cls, payload: dict) -> "RegistrationRequest":
        credentials = Credentials.from_payload(payload)
        if len(credentials.password) < 12:
            raise ValueError("Password must be at least 12 characters")
        return cls(email=credentials.email, password=credentials.password)


def required_text(payload: dict, key: str, max_length: int) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key.replace('_', ' ').capitalize()} is required")

    value = value.strip()
    if len(value) > max_length:
        raise ValueError(f"{key.replace('_', ' ').capitalize()} is too long")

    return value
