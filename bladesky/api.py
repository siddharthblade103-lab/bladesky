import base64
import http.client
import json
import socket
import ssl
import urllib.error
import urllib.request
from urllib.parse import urlsplit, urlunsplit


SYSTEM_PROMPT = """You are BladeSky, a cautious desktop assistant. The user has
explicitly asked you to help with the supplied screenshot. Return only strict
JSON matching {"actions":[...]} with no markdown or extra fields. Supported
actions:
- {"action":"click","x":integer,"y":integer}
- {"action":"double_click","x":integer,"y":integer}
- {"action":"type_text","text":string}
- {"action":"key_press","key":string}
- {"action":"hotkey","keys":[string,string,...]}
- {"action":"scroll","x":integer,"y":integer,"amount":integer}
- {"action":"wait","seconds":number}
- {"action":"done","message":string}
Coordinates are pixels from the screenshot's top-left. Use only a few necessary
actions, do not invent screen contents, and never include a done action except
as the final action. The user must approve each action individually. Do not
perform destructive, financial, security-sensitive, or irreversible actions.
If the task is unclear or cannot be completed safely, return one done action
explaining why. Do not claim that an action succeeded unless it is observable.
"""


class APIError(RuntimeError):
    pass


MAX_RESPONSE_BYTES = 1024 * 1024


def _completion_url(base_url):
    parts = urlsplit(base_url.strip())
    path = parts.path.rstrip("/")
    if path.endswith("/chat/completions"):
        return urlunsplit((parts.scheme, parts.netloc, path, "", ""))
    if not path:
        path = "/v1"
    return urlunsplit(
        (parts.scheme, parts.netloc, path + "/chat/completions", "", "")
    )


def request_plan(config, task, png_image, width, height, timeout=60):
    if not config.api_key.strip():
        raise APIError("No API key is configured. Add your key in Settings.")
    if not config.model.strip():
        raise APIError("No model is configured. Add a model name in Settings.")
    image = base64.b64encode(png_image).decode("ascii")
    user_content = [
        {
            "type": "text",
            "text": (
                "Task: {}\nScreenshot dimensions: {}x{} pixels."
                .format(task.strip(), width, height)
            ),
        },
        {
            "type": "image_url",
            "image_url": {"url": "data:image/png;base64," + image},
        },
    ]
    request_body = {
        "model": config.model.strip(),
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0,
    }
    request = urllib.request.Request(
        _completion_url(config.base_url),
        data=json.dumps(request_body).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + config.api_key.strip(),
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response_body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(response_body) > MAX_RESPONSE_BYTES:
                raise APIError("The API response exceeded the 1 MiB size limit.")
            response_data = json.loads(response_body.decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise APIError(
            "The API returned HTTP {}. Check the base URL, key, model, and provider limits."
            .format(error.code)
        )
    except urllib.error.URLError as error:
        reason = error.reason
        if isinstance(reason, socket.timeout):
            raise APIError("The API request timed out. Check the network and try again.")
        if isinstance(reason, ssl.SSLError) or "ssl" in str(reason).lower() or "tls" in str(
            reason
        ).lower():
            raise APIError(
                "TLS connection failed. Windows 7 may need system updates and current "
                "root certificates, or the API provider may require newer TLS support."
            )
        raise APIError(
            "Could not reach the API. Check the network and base URL: {}".format(reason)
        )
    except socket.timeout:
        raise APIError("The API request timed out. Check the network and try again.")
    except ssl.SSLError:
        raise APIError(
            "TLS connection failed. Windows 7 may need system updates and current "
            "root certificates, or the API provider may require newer TLS support."
        )
    except http.client.HTTPException as error:
        raise APIError("The API returned an invalid HTTP response: {}".format(error))
    except OSError as error:
        raise APIError("The network connection failed: {}".format(error))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise APIError("The API returned invalid JSON: {}".format(error))

    try:
        choices = response_data["choices"]
        content = choices[0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise APIError("The API response did not contain a chat completion.")
    if not isinstance(content, str):
        raise APIError("The model response must be plain JSON text.")
    return content
