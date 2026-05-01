import os

os.environ.setdefault("API_KEY", "test-api-key-0123456789")
os.environ.setdefault("ALLOW_PRIVATE_WEBHOOK_HOSTS", "true")

pytest_plugins = ["tests.fixtures.database"]
