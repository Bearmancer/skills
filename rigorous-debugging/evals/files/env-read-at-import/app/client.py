from app.config import API_URL


def endpoint(path):
    return f"{API_URL}/{path}"
