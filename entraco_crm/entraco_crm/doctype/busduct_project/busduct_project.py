# Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
# For license information, please see license.txt
"""Busduct Project — the original client project. Many contractors / OEMs enquire for the same project;
each enquiry links here so the team sees, in one place, who has asked, who was quoted and who won."""

import frappe
from frappe import _
from frappe.model.document import Document


class BusductProject(Document):
	def onload(self):
		if not self.is_new():
			from entraco_crm.enquiry_management.doctype.busduct_enquiry.busduct_enquiry import get_project_enquiries

			self.set_onload("enquiries", get_project_enquiries(self.name))

	def validate(self):
		self.project_name = (self.project_name or "").strip()
		dupe = frappe.db.get_value(
			"Busduct Project",
			{"project_name": self.project_name, "location": self.location or "", "name": ("!=", self.name or "")},
		)
		if dupe and self.is_new():
			frappe.msgprint(
				_("Project {0} at {1} is already registered as {2}").format(
					frappe.bold(self.project_name), self.location or "-", dupe
				),
				indicator="orange",
				title=_("Possible Duplicate"),
			)
