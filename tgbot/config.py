from configparser import ConfigParser
from dataclasses import dataclass
from typing import get_type_hints, get_origin, get_args, Union

__all__ = ("load_config", "Config", "TgBot", "Logging")


@dataclass
class Logging:
    level: str
    format: str
    file: str | None = None
    stdout: bool = False
    rotate: bool = False
    rotation: str = "1 day"
    compression: str = "zip"


@dataclass
class TgBot:
    token: str


@dataclass
class Config:
    tg_bot: TgBot
    logging: Logging


def convert_type(
    value: str, target_type: type
) -> str | int | float | bool | None:
    """Converts the string value to the target type."""
    if value == "" and target_type != str:
        return None

    # Verification for optional types (str | none, union [str, none])
    origin = get_origin(target_type)
    if origin is Union:
        args = get_args(target_type)
        if type(None) in args and len(args) == 2:
            non_none_type = next(arg for arg in args if arg is not type(None))
            return convert_type(value, non_none_type)

    # Standard transformations
    if target_type == str:
        return value
    elif target_type == bool:
        return value.lower() in ("true", "yes", "1", "y", "t")
    elif target_type == int:
        return int(value)
    elif target_type == float:
        return float(value)
    else:
        return value


def load_config(path: str | None = None) -> Config:
    config = ConfigParser()
    config.read(path or "config.ini")

    # Transformation of values for TgBot
    tg_bot_hints = get_type_hints(TgBot)
    tg_bot_params = {}
    for key, value in config["Telegram"].items():
        tg_bot_params[key] = convert_type(value, tg_bot_hints.get(key, str))

    # Transformation of values for Logging
    logging_hints = get_type_hints(Logging)
    logging_params = {}
    for key, value in config["Logging"].items():
        logging_params[key] = convert_type(value, logging_hints.get(key, str))

    return Config(TgBot(**tg_bot_params), Logging(**logging_params))
