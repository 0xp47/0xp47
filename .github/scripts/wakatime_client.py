"""Read-only WakaTime OAuth client for the profile generation workflows."""
import os
import time

import requests

BASE_URL = "https://api.wakatime.com/api/v1/users/current"
TOKEN_ENV = "WAKATIME_OAUTH_TOKEN"


def get_data(resource, params=None, retries=3):
    token = os.environ.get(TOKEN_ENV, "").strip()
    if not token:
        raise RuntimeError(f"Set the {TOKEN_ENV} repository secret to a personal WakaTime OAuth token.")

    for attempt in range(retries):
        try:
            response = requests.get(
                f"{BASE_URL}/{resource}",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                params=params,
                timeout=20,
                allow_redirects=False,
            )
        except requests.RequestException:
            reason = "network request failed"
            wait = 2 ** attempt
        else:
            status = response.status_code
            if status in (401, 403):
                raise RuntimeError(f"WakaTime {resource}: HTTP {status}; verify OAuth token and read scopes.")
            if status in (302, 429) or status >= 500:
                reason = f"HTTP {status}"
                try:
                    wait = max(1, min(60, int(response.headers.get("Retry-After", 2 ** attempt))))
                except (TypeError, ValueError):
                    wait = 2 ** attempt
            elif status in (200, 202):
                try:
                    payload = response.json()
                except ValueError:
                    raise RuntimeError(f"WakaTime {resource}: invalid JSON.") from None
                data = payload.get("data") if isinstance(payload, dict) else None
                if status == 202 or (isinstance(data, dict) and data.get("is_up_to_date") is False):
                    reason = "statistics are still processing"
                    wait = 5 * (attempt + 1)
                elif data is not None:
                    return data
                else:
                    raise RuntimeError(f"WakaTime {resource}: missing data in response.")
            else:
                raise RuntimeError(f"WakaTime {resource}: unexpected HTTP {status}.")

        if attempt + 1 < retries:
            print(f"WakaTime {resource}: {reason}; retrying in {wait}s.")
            time.sleep(wait)
    raise RuntimeError(f"WakaTime {resource}: {reason}; no data published.")


def get_stats(range_str="last_7_days", retries=3):
    data = get_data(f"stats/{range_str}", retries=retries)
    if not isinstance(data, dict) or not isinstance(data.get("human_readable_total"), str):
        raise RuntimeError(f"WakaTime stats/{range_str}: incomplete statistics.")
    return data
