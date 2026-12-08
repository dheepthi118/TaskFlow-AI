"""Common response envelope placeholders."""


def success_response(data, request_id):
    """TODO: Build the common success envelope."""
    raise NotImplementedError("Success response serialization is not implemented.")


def error_response(error, request_id):
    """TODO: Build the common error envelope without sensitive details."""
    raise NotImplementedError("Error response serialization is not implemented.")
