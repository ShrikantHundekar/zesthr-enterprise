"""The payslip header must not send an employee to the HR-only register (#22).

`slip.html` used to link every viewer to `/payroll/?month=…&year=…`, which
answers 403 for anyone without `core.view_payroll_report`. Employees now get
their own portal instead, and payroll-capable roles keep the register link.
"""

from datetime import date
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from apps.organizations.models import OrganizationMembership
from core import roles
from core.models import Salary, default_organization
from core.tests.test_permissions import make_user


def make_slip(user, **overrides):
    from core.models import Employee

    employee = Employee.objects.create(
        user=user,
        name=f"{user.username.title()} Person",
        designation="Dev",
        basic_salary=Decimal("30000"),
        joined_on=date(2025, 1, 1),
    )
    values = dict(emp=employee, month=1, year=2026, gross=30000, net=28500)
    values.update(overrides)
    return Salary.objects.create(**values)


class PayslipBackLinkTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.employee_user = make_user("emp-back-link", roles.EMPLOYEE)
        cls.employee_slip = make_slip(cls.employee_user)

        cls.payroll_user = make_user("payroll-back-link", roles.PAYROLL_OFFICER)
        cls.payroll_employee = make_slip(cls.payroll_user)

    def login(self, user):
        self.client.force_login(user)
        return self.client

    def test_employee_slip_links_to_their_own_portal(self):
        response = self.login(self.employee_user).get(reverse("slip", args=[self.employee_slip.pk]))

        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn("Back to My Portal", html)
        self.assertIn(reverse("dashboard"), html)
        self.assertNotIn("Back to Register", html)

    def test_payroll_role_keeps_the_register_link(self):
        response = self.login(self.payroll_user).get(reverse("slip", args=[self.payroll_employee.pk]))

        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn("Back to Register", html)
        self.assertIn(f"{reverse('payroll')}?month=1&year=2026", html)
        self.assertNotIn("Back to My Portal", html)

    def test_downloaded_payslip_matches_what_the_screen_shows(self):
        response = self.login(self.employee_user).get(
            reverse("slip_download", args=[self.employee_slip.pk])
        )

        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn("Back to My Portal", html)
        self.assertNotIn("Back to Register", html)

    def test_employee_still_cannot_open_a_colleagues_slip(self):
        # Unchanged behaviour, asserted so the link fix cannot quietly widen it.
        other_slip = make_slip(make_user("other-back-link", roles.EMPLOYEE))
        response = self.login(self.employee_user).get(reverse("slip", args=[other_slip.pk]))
        self.assertEqual(response.status_code, 404)
