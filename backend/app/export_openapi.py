"""Print the OpenAPI document.

uv run python -m app.export_openapi > ../frontend/openapi.json
"""

import json
import sys

from app.main import create_app

if __name__ == "__main__":
    json.dump(create_app().openapi(), sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
