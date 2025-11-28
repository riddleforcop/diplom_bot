from .group_form_interaction import register_group_form_interaction
from .group_selection import register_group_selection

from .group import register_group_name_change, register_performance_list_change
from .students import register_student_list_interaction

__all__ = [
    "register_group_form_interaction",
    "register_group_selection",
    "register_group_name_change",
    "register_performance_list_change",
    "register_student_list_interaction"
]