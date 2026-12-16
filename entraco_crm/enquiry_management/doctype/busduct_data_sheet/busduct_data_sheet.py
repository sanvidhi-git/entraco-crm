# Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
# For license information, please see license.txt
"""Busduct Data Sheet — format F-Sales-03, the technical data sheet sent with the offer."""

import frappe
from frappe.model.document import Document


class BusductDataSheet(Document):
	def on_update(self):
		if self.busduct_enquiry and not frappe.db.get_value("Busduct Enquiry", self.busduct_enquiry, "data_sheet"):
			frappe.db.set_value("Busduct Enquiry", self.busduct_enquiry, "data_sheet", self.name, update_modified=False)

	def on_trash(self):
		if self.busduct_enquiry and frappe.db.get_value("Busduct Enquiry", self.busduct_enquiry, "data_sheet") == self.name:
			frappe.db.set_value("Busduct Enquiry", self.busduct_enquiry, "data_sheet", None, update_modified=False)
