from .authorization import register_authorization
from .cancel import register_cancel
from .keyboard_menu import register_menu
from .logout import register_logout
from .parsing_schedule import register_parsing_schedule_check
from .parsing_schedule_teacher import register_parsing_schedule_teacher_check
from .performance_debts import register_performance_debts_check
from .requested_data_sending import register_requested_data_sending
from .role_change import register_role_chenge

from .change_of_requested_data import (register_learning_schedule_change,
                                       register_mailings_link_change,
                                       register_problem_reporting_email_change,
                                       register_reports_change,
                                       register_retakes_change,
                                       register_schedule_change,
                                       register_work_schedule_change)

from .employee_management import register_employees_del, register_employee_add

from .group_management.group_data_editing import (
    register_group_form_interaction,
    register_group_name_change,
    register_group_selection,
    register_performance_list_change,
    register_student_list_interaction
)

from .group_management.group_list_editing import (register_group_add,
                                                  register_group_del)

from .mailing import (register_mailing_data_processing,
                      register_mailing_form_interaction,
                      register_manager_mailing_form,
                      register_teacher_mailing_form)

from .personal_data_editing import (register_change_user_password,
                                    register_login_change,
                                    register_password_change)

__all__ = [
    "register_authorization",
    "register_cancel",
    "register_logout",
    "register_menu",
    "register_parsing_schedule_check",
    "register_parsing_schedule_teacher_check",
    "register_performance_debts_check",
    "register_requested_data_sending",
    "register_role_chenge",

    "register_learning_schedule_change",
    "register_mailings_link_change",
    "register_problem_reporting_email_change",
    "register_reports_change",
    "register_retakes_change",
    "register_schedule_change",
    "register_work_schedule_change",

    "register_employees_del",
    "register_employee_add",

    "register_group_form_interaction",
    "register_group_name_change",
    "register_group_selection",
    "register_performance_list_change",
    "register_student_list_interaction",

    "register_group_add",
    "register_group_del",

    "register_mailing_data_processing",
    "register_mailing_form_interaction",
    "register_manager_mailing_form",
    "register_teacher_mailing_form",

    "register_change_user_password",
    "register_login_change",
    "register_password_change"
]
