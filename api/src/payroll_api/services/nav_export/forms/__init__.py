"""NAV form generátorok — minden évben új formátum-szám.

A 2026-os év kódja: 26 prefixszel.
"""
from .form_t1041 import generate_26t1041, T1041Employer, T1041Person, T1041Entry
from .form_2608m import (
    generate_2608m, generate_2608a,
    Form2608Period, Form2608EmployeeLine, Form2608Employer,
)
from .form_t1042e import generate_t1042e, T1042EKind, T1042EEmployer, T1042EWorker

__all__ = [
    "generate_26t1041",
    "T1041Employer",
    "T1041Person",
    "T1041Entry",
    "generate_2608m",
    "generate_2608a",
    "Form2608Period",
    "Form2608EmployeeLine",
    "Form2608Employer",
    "generate_t1042e",
    "T1042EKind",
    "T1042EEmployer",
    "T1042EWorker",
]
