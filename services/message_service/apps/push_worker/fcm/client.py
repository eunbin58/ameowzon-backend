import json
import logging
import os

from services.message_service.apps.msg_service.repositories.friend_repo import FriendRepository

logger = logging.getLogger(__name__)

try:
    import requests
except Exception:
    requests = None

try:
    from google.auth.transport.requests import Request as GoogleRequest
    from google.oauth2 import service_account
except Exception:
    service_account = None
    GoogleRequest = None


def _get_access_token():
    if service_account is None or GoogleRequest is None:
        return None, "google-auth not installed"

    sa_json = os.getenv("FCM_SERVICE_ACCOUNT_JSON", "")
    if not sa_json:
        return None, "missing FCM_SERVICE_ACCOUNT_JSON"

    try:
        info = json.loads(sa_json)
    except Exception:
        return None, "invalid FCM_SERVICE_ACCOUNT_JSON"

    scopes = ["https://www.googleapis.com/auth/firebase.messaging"]
    creds = service_account.Credentials.from_service_account_info(info, scopes=scopes)
    creds.refresh(GoogleRequest())
    return creds.token, None


def _build_critical_push_data(
    payload: dict,
    event_type: str | None,
    target_user_id: str | None = None,
) -> dict[str, str] | None:
    if event_type != "CRITICAL_ALERT":
        return None

    raw = payload.get("data")
    parsed = _parse_data_payload(raw)
    if not parsed:
        return None

    inner = parsed.get("payload")
    if isinstance(inner, str):
        try:
            inner = json.loads(inner)
        except Exception:
            return None

    if not isinstance(inner, dict):
        inner = parsed

    phone_number = inner.get("phone_number")
    if not isinstance(phone_number, str) or not phone_number.strip():
        return None

    fcm_data = {
        "event_type": "CRITICAL_PUSH",
        "phone_number": phone_number.strip(),
    }

    from_user_id = inner.get("from_user_id")
    if isinstance(from_user_id, str) and from_user_id.strip():
        fcm_data["from_user_id"] = from_user_id.strip()

    to_user_id = target_user_id if isinstance(target_user_id, str) and target_user_id.strip() else inner.get("to_user_id")
    if isinstance(to_user_id, str) and to_user_id.strip():
        fcm_data["to_user_id"] = to_user_id.strip()

    from_id = fcm_data.get("from_user_id")
    to_id = fcm_data.get("to_user_id")
    if from_id and to_id:
        try:
            nickname = FriendRepository().get_friend_nickname(user_id=to_id, friend_user_id=from_id)
            if nickname:
                fcm_data["nickname"] = nickname
        except Exception as exc:
            logger.warning(
                "FCM nickname lookup failed from_user_id=%s to_user_id=%s error=%s",
                from_id,
                to_id,
                exc,
            )

    return fcm_data


def _to_fcm_data_value(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _build_state_refresh_data(
    payload: dict,
    event_type: str | None,
    target_user_id: str | None = None,
) -> dict[str, str] | None:
    if event_type != "STATE_REFRESH":
        return None

    parsed = _parse_data_payload(payload.get("data")) or {}
    fcm_data: dict[str, str] = {
        "event_type": "STATE_REFRESH",
        "refresh": "1",
    }

    for key, value in parsed.items():
        if not isinstance(key, str):
            continue
        converted = _to_fcm_data_value(value)
        if converted is not None:
            fcm_data[key] = converted

    to_user_id = target_user_id if isinstance(target_user_id, str) and target_user_id.strip() else payload.get("to_user_id")
    if isinstance(to_user_id, str) and to_user_id.strip():
        fcm_data["to_user_id"] = to_user_id.strip()

    return fcm_data


def _build_friend_event_data(
    payload: dict,
    event_type: str | None,
    target_user_id: str | None = None,
) -> dict[str, str] | None:
    friend_event_types = {"FRIEND_REQUEST", "FRIEND_ACCEPTED", "FRIEND_REJECTED"}
    if event_type not in friend_event_types:
        return None

    parsed = _parse_data_payload(payload.get("data")) or {}
    fcm_data: dict[str, str] = {
        "event_type": event_type,
    }

    for key, value in parsed.items():
        if not isinstance(key, str):
            continue
        if key == "event_type":
            continue
        converted = _to_fcm_data_value(value)
        if converted is not None:
            fcm_data[key] = converted

    to_user_id = target_user_id if isinstance(target_user_id, str) and target_user_id.strip() else payload.get("to_user_id")
    if isinstance(to_user_id, str) and to_user_id.strip():
        fcm_data["to_user_id"] = to_user_id.strip()

    return fcm_data


def _parse_data_payload(raw) -> dict | None:
    if isinstance(raw, dict):
        return raw

    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except Exception:
            return None
        return parsed if isinstance(parsed, dict) else None

    return None


def send_fcm(
    token: str,
    payload: dict,
    event_type: str | None = None,
    target_user_id: str | None = None,
):
    if requests is None:
        return False, "requests not installed"

    project_id = os.getenv("FCM_PROJECT_ID", "")
    if not project_id:
        return False, "missing FCM_PROJECT_ID"

    access_token, err = _get_access_token()
    if err:
        return False, err

    url = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
    critical_data = _build_critical_push_data(
        payload,
        event_type=event_type,
        target_user_id=target_user_id,
    )
    state_refresh_data = _build_state_refresh_data(
        payload,
        event_type=event_type,
        target_user_id=target_user_id,
    )
    friend_event_data = _build_friend_event_data(
        payload,
        event_type=event_type,
        target_user_id=target_user_id,
    )
    message = {
        "token": token,
    }
    if critical_data:
        message["data"] = critical_data
        logger.info(
            "FCM mode=data-only db_event_type=%s event_type=%s to_user_id=%s",
            event_type,
            critical_data.get("event_type"),
            critical_data.get("to_user_id"),
        )
    elif state_refresh_data:
        message["data"] = state_refresh_data
        logger.info(
            "FCM mode=data-only db_event_type=%s event_type=%s to_user_id=%s",
            event_type,
            state_refresh_data.get("event_type"),
            state_refresh_data.get("to_user_id"),
        )
    elif friend_event_data:
        message["data"] = friend_event_data
        logger.info(
            "FCM mode=data-only db_event_type=%s event_type=%s to_user_id=%s",
            event_type,
            friend_event_data.get("event_type"),
            friend_event_data.get("to_user_id"),
        )
    else:
        notification = {
            "title": payload.get("title") or "New notification",
            "body": payload.get("body") or "You have a new message",
        }
        message["notification"] = notification
        raw_data = payload.get("data")
        raw_event_type = raw_data.get("event_type") if isinstance(raw_data, dict) else None
        logger.info(
            "FCM mode=notification db_event_type=%s data_present=%s data_event_type=%s",
            event_type,
            raw_data is not None,
            raw_event_type,
        )

    body = {"message": message}

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }

    resp = requests.post(url, headers=headers, data=json.dumps(body), timeout=5)
    if 200 <= resp.status_code < 300:
        return True, None
    return False, f"FCM error {resp.status_code}: {resp.text[:200]}"
