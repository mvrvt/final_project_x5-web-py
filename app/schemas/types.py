from typing import Annotated

from pydantic import AfterValidator


def reject_null_byte(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Строка не должна содержать нулевой байт")
    return value


DatabaseText = Annotated[str, AfterValidator(reject_null_byte)]
