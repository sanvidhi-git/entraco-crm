# Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
# For license information, please see license.txt
"""Design Input Task (BRD CRM-06 / CRM-C02): a task raised from an enquiry to the design team (Kerala), with the
SLD, layout and BOQ attached, a due date, and a status that sales sees on the enquiry.

A Technical Clearance task replaces the bare to-do of the first version: completing it as Cleared (or Cleared with
Deviations) clears the enquiry."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import date_diff, getdate, nowdate

OPEN_STATUSES = ("Open", "In Progress", "Awaiting Client Input")
CLEARED = ("Cleared", "Cleared with Deviations")


class DesignInputTask(Document):
	def validate(self):
		self.set_from_enquiry()
		if not self.requested_by:
			self.requested_by = frappe.session.user
		if not self.requested_on:
			self.requested_on = nowdate()
		if not self.subject:
			self.subject = f"{self.task_type}: {self.project_name or self.busduct_enquiry}"
		if self.status == "Completed":
			if not self.result:
				frappe.throw(_("Give the result of the design task before completing it"), title=_("Result Missing"))
			if not self.completed_on:
				self.completed_on = nowdate()
			self.days_taken = date_diff(self.completed_on, self.requested_on)
		else:
			self.completed_on = None
			self.days_taken = 0

	def set_from_enquiry(self):
		e = frappe.db.get_value("Busduct Enquiry", self.busduct_enquiry,
			["busduct_project", "project_name", "customer_name", "sales_office", "enquiry_owner", "rating_summary",
				"busduct_types", "total_qty_mtr"], as_dict=True)
		if not e:
			return
		self.busduct_project = e.busduct_project
		self.project_name = e.project_name
		self.customer_name = e.customer_name
		self.sales_office = e.sales_office
		self.enquiry_owner = e.enquiry_owner
		self.scope_summary = ", ".join(x for x in (e.busduct_types, e.rating_summary,
			f"{e.total_qty_mtr:g} m" if e.total_qty_mtr else "") if x)

	def on_update(self):
		self.sync_assignment()
		if self.task_type == "Technical Clearance":
			self.update_enquiry_clearance()

	def on_trash(self):
		close_todos(self)

	def sync_assignment(self):
		if self.status in OPEN_STATUSES:
			if not frappe.db.exists("ToDo", {"reference_type": self.doctype, "reference_name": self.name,
					"allocated_to": self.assigned_to, "status": "Open"}):
				close_todos(self)
				from frappe.desk.form.assign_to import _add as assign

				assign({
					"assign_to": [self.assigned_to], "doctype": self.doctype, "name": self.name,
					"description": self.subject, "date": self.required_by, "priority": self.priority,
				}, ignore_permissions=True, validate_assignees=False)
		else:
			close_todos(self)

	def update_enquiry_clearance(self):
		enquiry = frappe.get_doc("Busduct Enquiry", self.busduct_enquiry)
		changed = False
		if self.status in OPEN_STATUSES and not enquiry.forwarded_on:
			enquiry.forward_to, enquiry.forwarded_on, changed = self.assigned_to, self.requested_on, True
		if self.status == "Completed" and self.result in CLEARED and not enquiry.cleared_on:
			enquiry.cleared_on = self.completed_on
			remarks = self.result + (f": {self.design_remarks}" if self.design_remarks else "")
			enquiry.clearance_remarks = remarks
			changed = True
		if changed:
			enquiry.flags.ignore_permissions = True
			enquiry.save()


def close_todos(doc):
	for todo in frappe.get_all("ToDo", filters={"reference_type": doc.doctype, "reference_name": doc.name, "status": "Open"},
			pluck="name"):
		frappe.db.set_value("ToDo", todo, "status", "Closed")


def enquiry_tasks(enquiry):
	return frappe.get_all("Design Input Task", filters={"busduct_enquiry": enquiry},
		fields=["name", "task_type", "assigned_to", "required_by", "status", "result", "completed_on"],
		order_by="creation asc")


def open_tasks(enquiry, task_type=None):
	filters = {"busduct_enquiry": enquiry, "status": ("in", OPEN_STATUSES)}
	if task_type:
		filters["task_type"] = task_type
	return frappe.get_all("Design Input Task", filters=filters, pluck="name")


@frappe.whitelist()
def make_design_task(enquiry, task_type="Technical Clearance", assigned_to=None, required_by=None, instructions=None,
		priority="Medium"):
	"""Raise a design input task from an enquiry, with the enquiry's attachments as its inputs."""
	from frappe.utils import add_days, cint

	from entraco_crm.utils.settings import crm_settings

	e = frappe.get_doc("Busduct Enquiry", enquiry)
	e.check_permission("read")
	frappe.has_permission("Design Input Task", "create", throw=True)
	s = crm_settings()
	assigned_to = assigned_to or e.forward_to or s.default_clearance_user
	if not assigned_to:
		frappe.throw(_("Select the design engineer"))
	if not required_by:
		required_by = add_days(nowdate(), cint(s.design_task_due_days) or 3)
		if e.submission_due_date and getdate(e.submission_due_date) >= getdate(nowdate()):
			required_by = min(getdate(required_by), getdate(e.submission_due_date))
	doc = frappe.get_doc({
		"doctype": "Design Input Task", "busduct_enquiry": enquiry, "task_type": task_type, "assigned_to": assigned_to,
		"required_by": required_by, "instructions": instructions, "priority": priority or "Medium",
	})
	for f in frappe.get_all("File", filters={"attached_to_doctype": "Busduct Enquiry", "attached_to_name": enquiry},
			fields=["file_name", "file_url"], order_by="creation asc"):
		doc.append("inputs", {"document_type": guess_document_type(f.file_name), "description": f.file_name,
			"attachment": f.file_url, "received": 1})
	doc.insert()
	return doc.name


def guess_document_type(file_name):
	n = (file_name or "").lower()
	for key, kind in (("sld", "SLD"), ("single line", "SLD"), ("boq", "Tender BOQ"), ("layout", "Layout / Route Drawing"),
			("route", "Layout / Route Drawing"), ("spec", "Technical Specification"), ("survey", "Site Survey / Photos")):
		if key in n:
			return kind
	return "Other"
