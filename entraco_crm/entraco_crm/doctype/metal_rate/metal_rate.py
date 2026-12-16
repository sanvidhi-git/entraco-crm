# Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
# For license information, please see license.txt
"""Metal Rate (BRD SAL-01): dated copper / aluminium (and other metal) rate per kg with its source.
Quotations price busduct lines from the latest rate on or before their metal-rate date."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class MetalRate(Document):
	def validate(self):
		if flt(self.rate) <= 0:
			frappe.throw(_("Rate must be greater than zero"))
		dupe = frappe.db.get_value("Metal Rate", {"metal": self.metal, "rate_date": self.rate_date, "source": self.source,
			"name": ("!=", self.name or "")})
		if dupe:
			frappe.throw(_("{0} rate from {1} for {2} is already recorded in {3}").format(
				self.metal, self.source, frappe.format(self.rate_date, "Date"), dupe))
