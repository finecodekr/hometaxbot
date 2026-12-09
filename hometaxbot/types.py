from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from types import UnionType
from typing import get_args, get_type_hints
from zoneinfo import ZoneInfo

import dateutil.parser


@dataclass
class HometaxModel:
    def __setattr__(self, key, value):
        super().__setattr__(key, convert_field_type(get_type_hints(self.__class__)[key], value))


def convert_field_type(to_type, value):
    # 홈택스는 빈 값을 ''로 준다. 날짜·금액은 ''를 바꿀 수 없으므로 값이 없는 것으로 본다.
    if value is None or (value == '' and to_type in (date, datetime, Decimal)):
        return None

    # Enum들의 합(models.신고서종류코드)은 값을 가진 Enum의 멤버로 바꾼다. 어느 Enum에도 없는 값이면 KeyError다.
    if isinstance(to_type, UnionType):
        return value if isinstance(value, to_type) else {member.value: member for enum in get_args(to_type) for member in enum}[value]

    if (to_type, type(value)) in hometax_field_mapping:
        return hometax_field_mapping[to_type, type(value)](to_type, value)

    if isinstance(to_type, type) and not isinstance(value, to_type):
        return to_type(value)

    return value


hometax_field_mapping = {
    (date, str): lambda to_type, value: parse_date(value),
    (datetime, str): lambda to_type, value: dateutil.parser.parse(value).replace(tzinfo=ZoneInfo('Asia/Seoul')),
    (Enum, str): lambda to_type, value: to_type(value),
    (Enum, Enum): lambda to_type, value: value,
}


def parse_date(value: str) -> date:
    if len(value) == 6:
        value += '01'
    return dateutil.parser.parse(value).date()