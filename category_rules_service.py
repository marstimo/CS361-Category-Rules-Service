import json
import os
import time
from typing import Any, Dict, List, Optional

REQUEST_FILE = "category_rules_request.json"
RESPONSE_FILE = "category_rules_done.json"
ERROR_FILE = "category_rules_error.json"
DEFAULT_CONFIG_FILE = "category_rules_config.json"

POLL_INTERVAL = 0.10


def safe_remove(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def read_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def write_json(path: str, data: Dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)


def normalize_text(value: Any) -> str:
    return str(value).strip().casefold()


def validate_request(request_data: Dict[str, Any]) -> None:
    required_fields = ["action", "category"]
    missing_fields = [field for field in required_fields if field not in request_data]
    if missing_fields:
        raise ValueError(f"Missing required field(s): {', '.join(missing_fields)}")

    if request_data["action"] not in {"validate", "canonicalize"}:
        raise ValueError("action must be either 'validate' or 'canonicalize'.")

    if not isinstance(request_data["category"], str) or not request_data["category"].strip():
        raise ValueError("category must be a non-empty string.")

    if "configPath" in request_data:
        if not isinstance(request_data["configPath"], str) or not request_data["configPath"].strip():
            raise ValueError("configPath must be a non-empty string if provided.")


def load_config(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        raise FileNotFoundError(f"Config JSON file not found: {path}")

    config = read_json(path)
    if not isinstance(config, dict):
        raise ValueError("Config JSON must be an object.")

    allowed_categories = config.get("allowedCategories")
    aliases = config.get("aliases")

    if not isinstance(allowed_categories, list) or not all(isinstance(item, str) and item.strip() for item in allowed_categories):
        raise ValueError("allowedCategories must be a list of non-empty strings.")

    if aliases is None:
        aliases = {}

    if not isinstance(aliases, dict):
        raise ValueError("aliases must be an object mapping alias -> canonical category.")

    for alias_key, alias_value in aliases.items():
        if not isinstance(alias_key, str) or not alias_key.strip():
            raise ValueError("All alias keys must be non-empty strings.")
        if not isinstance(alias_value, str) or not alias_value.strip():
            raise ValueError("All alias values must be non-empty strings.")

    return {
        "allowedCategories": allowed_categories,
        "aliases": aliases
    }


def build_allowed_lookup(allowed_categories: List[str]) -> Dict[str, str]:
    return {normalize_text(category): category.strip() for category in allowed_categories}


def build_alias_lookup(aliases: Dict[str, str]) -> Dict[str, str]:
    return {normalize_text(alias): canonical.strip() for alias, canonical in aliases.items()}


def resolve_canonical_category(raw_category: str, allowed_lookup: Dict[str, str], alias_lookup: Dict[str, str]) -> Optional[str]:
    normalized_input = normalize_text(raw_category)

    if normalized_input in allowed_lookup:
        return allowed_lookup[normalized_input]

    if normalized_input in alias_lookup:
        return alias_lookup[normalized_input]

    return None


def process_validate(category: str, allowed_lookup: Dict[str, str], alias_lookup: Dict[str, str]) -> Dict[str, Any]:
    canonical_category = resolve_canonical_category(category, allowed_lookup, alias_lookup)
    is_valid = canonical_category is not None

    return {
        "status": "ok",
        "action": "validate",
        "inputCategory": category,
        "isValid": is_valid,
        "canonicalCategory": canonical_category
    }


def process_canonicalize(category: str, allowed_lookup: Dict[str, str], alias_lookup: Dict[str, str]) -> Dict[str, Any]:
    canonical_category = resolve_canonical_category(category, allowed_lookup, alias_lookup)

    return {
        "status": "ok",
        "action": "canonicalize",
        "inputCategory": category,
        "canonicalCategory": canonical_category,
        "wasMapped": canonical_category is not None and canonical_category != category.strip()
    }

def process_one_request() -> None:
    safe_remove(RESPONSE_FILE)
    safe_remove(ERROR_FILE)

    request_data = read_json(REQUEST_FILE)
    if not isinstance(request_data, dict):
        raise ValueError("Request file must contain a JSON object.")

    print("\n--- CATEGORY RULES SERVICE ---")
    print("Request received:")
    print(request_data)

    validate_request(request_data)

    action = request_data["action"]
    category = request_data["category"].strip()
    config_path = request_data.get("configPath", DEFAULT_CONFIG_FILE)

    config = load_config(config_path)
    allowed_lookup = build_allowed_lookup(config["allowedCategories"])
    alias_lookup = build_alias_lookup(config["aliases"])

    response = (
        process_validate(category, allowed_lookup, alias_lookup)
        if action == "validate"
        else process_canonicalize(category, allowed_lookup, alias_lookup)
    )

    write_json(RESPONSE_FILE, response)

    print("Response written:")
    print(response)
    print("-------------------------------\n")


def run_service() -> None:
    print("Category Rules Service running.")
    print(f"Watching for: {REQUEST_FILE}")

    while True:
        try:
            if os.path.exists(REQUEST_FILE):
                try:
                    process_one_request()
                except json.JSONDecodeError:
                    write_json(ERROR_FILE, {"status": "error", "message": "Invalid JSON in request file."})
                except Exception as exc:
                    write_json(ERROR_FILE, {"status": "error", "message": str(exc)})
                finally:
                    safe_remove(REQUEST_FILE)

            time.sleep(POLL_INTERVAL)
        except KeyboardInterrupt:
            print("\nService stopped.")
            break


if __name__ == "__main__":
    run_service()