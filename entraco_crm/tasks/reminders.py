"""Daily nudges: follow-ups due today and offers due within two days become ToDos for the owner,
which shows in the desk notifications and the user's to-do list."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, nowdate

OPEN = ("Open", "Under Technical Clearance", "Technically Cleared", "Quoted", "PO Received")


def send_daily_reminders():
	if not cint(frappe.db.get_single_value("Entraco CRM Settings", "send_follow_up_reminders")):
		return
	today = nowdate()
	for e in frappe.get_all("Busduct Enquiry", filters={"status": ("in", OPEN), "next_follow_up_date": ("<=", today)},
			fields=["name", "project_name", "customer_name", "follow_up_by", "enquiry_owner", "next_follow_up_date"]):
		_remind(e.name, e.follow_up_by or e.enquiry_owner, _("Follow up {0} ({1}) - due {2}").format(
			e.customer_name, e.project_name, frappe.format(e.next_follow_up_date, "Date")), e.next_follow_up_date)
	for e in frappe.get_all("Busduct Enquiry", filters={"status": ("in", ("Open", "Under Technical Clearance", "Technically Cleared")),
			"submission_due_date": ("between", (today, add_days(today, 2)))},
			fields=["name", "project_name", "customer_name", "enquiry_owner", "submission_due_date"]):
		_remind(e.name, e.enquiry_owner, _("Offer due on {0} for {1} ({2})").format(
			frappe.format(e.submission_due_date, "Date"), e.customer_name, e.project_name), e.submission_due_date)
	frappe.db.commit()


def _remind(enquiry, user, description, date):
	if not user or not frappe.db.exists("User", {"name": user, "enabled": 1}):
		return
	if frappe.db.exists("ToDo", {"reference_type": "Busduct Enquiry", "reference_name": enquiry, "allocated_to": user,
			"status": "Open", "description": description}):
		return
	frappe.get_doc({
		"doctype": "ToDo",
		"allocated_to": user,
		"reference_type": "Busduct Enquiry",
		"reference_name": enquiry,
		"description": description,
		"date": date,
		"priority": "Medium",
		"assigned_by": "Administrator",
	}).insert(ignore_permissions=True)
