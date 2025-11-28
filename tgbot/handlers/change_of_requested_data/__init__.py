from .learning_schedule_url import register_learning_schedule_change
from .mailings_url import register_mailings_link_change
from .problem_reporting_email import register_problem_reporting_email_change
from .reports_url import register_reports_change
from .retakes_url import register_retakes_change
from .schedule_url import register_schedule_change
from .work_schedule_url import register_work_schedule_change

__all__ = [
    "register_learning_schedule_change",
    "register_mailings_link_change",
    "register_problem_reporting_email_change",
    "register_reports_change",
    "register_retakes_change",
    "register_schedule_change",
    "register_work_schedule_change"
]