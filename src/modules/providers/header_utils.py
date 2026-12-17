"""Forward only content metadata, response preferences and client identification."""

FORWARDABLE_HEADERS = {
    "accept",
    "content-encoding",
    "content-type",
    "user-agent",
}


def copy_forwardable_headers(headers):
    result = {}

    for name, value in headers.items():
        lower_name = name.lower()
        if value is None or value == "":
            continue
        if lower_name not in FORWARDABLE_HEADERS:
            continue
        if lower_name in result:
            result[lower_name] = f"{result[lower_name]}, {value}"
        else:
            result[lower_name] = str(value)

    return result
